from odoo import api, fields, models, _
from odoo.exceptions import UserError

class RadiologyCommissionPaymentWizard(models.TransientModel):
    _name = "radiology.odooextra_sales_mdck_commission.payment.wizard"
    _description = "Wizard de Paiement de Commissions"

    payment_category = fields.Selection(
        [("odooextra_sales_mdck_commission", "odooextra_sales_mdck_commission"), ("night_shift", "Garde de Nuit")],
        string="Catégorie",
        required=True,
        default="odooextra_sales_mdck_commission",
    )
    radiologist_id = fields.Many2one(
        "hr.employee",
        string="Personnel",
        required=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id,
    )
    amount_total = fields.Monetary(
        string="Total Dû",
        readonly=True,
    )
    amount_to_pay = fields.Monetary(
        string="Montant à Régler",
        required=True,
    )
    date = fields.Date(
        string="Date de Règlement",
        required=True,
        default=fields.Date.context_today,
    )
    payment_type = fields.Selection(
        [("cash", "Espèces (Caisse)"), ("bank", "Virement / Chèque (Banque)")],
        string="Mode de Règlement",
        required=True,
        default="cash",
    )
    motif_id = fields.Many2one(
        "radiology.cash.motif",
        string="Motif (Caisse)",
    )
    bank_motif_id = fields.Many2one(
        "radiology.bank.motif",
        string="Motif (Banque)",
    )
    notes = fields.Text(string="Notes / Justification")
    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Pièces Justificatives",
        help="Scanner de la pièce, reçu, preuve de virement, etc.",
    )

    @api.onchange('payment_type')
    def _onchange_payment_type(self):
        if self.payment_type == 'cash':
            self.bank_motif_id = False
        else:
            self.motif_id = False

    @api.onchange('radiologist_id', 'date', 'payment_category')
    def _onchange_description(self):
        if self.radiologist_id and self.date:
            date_str = self.date.strftime('%d/%m/%Y') if hasattr(self.date, 'strftime') else str(self.date)
            prefix = "Règlement odooextra_sales_mdck_commission" if self.payment_category == 'odooextra_sales_mdck_commission' else "Règlement Garde de Nuit"
            self.notes = f"{prefix} - {self.radiologist_id.name} - {date_str}"

    def action_confirm(self):
        self.ensure_one()
        if self.amount_to_pay <= 0:
            raise UserError(_("Le montant doit être supérieur à zéro."))

        date_str = self.date.strftime('%d/%m/%Y') if hasattr(self.date, 'strftime') else str(self.date)
        is_comm = self.payment_category == 'odooextra_sales_mdck_commission'
        is_night = self.payment_category == 'night_shift'
        prefix = "Règlement odooextra_sales_mdck_commission" if is_comm else "Règlement Garde de Nuit"
        default_notes = f"{prefix} - {self.radiologist_id.name} - {date_str}"
        
        vals = {
            "operation_type": "withdrawal",
            "amount": self.amount_to_pay,
            "date": self.date,
            "radiologist_id": self.radiologist_id.id,
            "is_commission_payment": is_comm,
            "is_night_shift_payment": is_night,
            "notes": self.notes or default_notes,
            "attachment_ids": [(6, 0, self.attachment_ids.ids)],
        }

        if self.payment_type == "cash":
            if not self.motif_id:
                # Try to find a default withdrawal motif
                self.motif_id = self.env['radiology.cash.motif'].search([('operation_type', '=', 'withdrawal')], limit=1)
            vals["motif_id"] = self.motif_id.id
            self.env["radiology.cash.operation"].create(vals)
        else:
            if not self.bank_motif_id:
                self.bank_motif_id = self.env['radiology.bank.motif'].search([('operation_type', '=', 'withdrawal')], limit=1)
            vals["motif_id"] = self.bank_motif_id.id
            self.env["radiology.bank.operation"].create(vals)

        message = _("Le paiement de la odooextra_sales_mdck_commission a été enregistré.") if is_comm else _("Le paiement de la garde de nuit a été enregistré.")
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("Succès"),
            "message": message,
            "type": "success",
            "sticky": False,
            "next": {"type": "ir.actions.client", "tag": "reload"},
        }}
