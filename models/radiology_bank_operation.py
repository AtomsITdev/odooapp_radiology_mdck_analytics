from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RadiologyBankMotif(models.Model):
    _name = "radiology.bank.motif"
    _description = "Bank Operation Motif"

    name = fields.Char(string="Motif", required=True)
    operation_type = fields.Selection(
        [("deposit", "Dépôt"), ("withdrawal", "Retrait")],
        string="Type Préféré",
        help="Type d'opération par défaut pour ce motif (optionnel).",
    )

    _sql_constraints = [("name_uniq", "unique (name)", "Ce motif existe déjà !")]


class RadiologyBankOperation(models.Model):
    _name = "radiology.bank.operation"
    _description = "Bank Operation"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Référence",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    operation_type = fields.Selection(
        [("deposit", "Dépôt"), ("withdrawal", "Retrait")],
        string="Type d'opération",
        required=True,
        default="deposit",
        tracking=True,
    )
    amount = fields.Monetary(string="Montant", required=True, tracking=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Devise",
        default=lambda self: self.env.company.currency_id,
    )
    date = fields.Date(
        string="Date",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    employee_id = fields.Many2one(
        "res.users",
        string="Employé",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    motif_id = fields.Many2one(
        "radiology.bank.motif",
        string="Motif",
        required=True,
        tracking=True,
    )
    is_virement = fields.Boolean(
        string="Est un virement",
        default=False,
    )
    radiologist_id = fields.Many2one(
        "hr.employee",
        string="Bénéficiaire",
        help="Radiologue, Gardien ou autre personnel bénéficiaire",
        tracking=True,
    )
    is_commission_payment = fields.Boolean(
        string="Acompte / Paiement odooextra_sales_mdck_commission",
        default=False,
        tracking=True,
    )
    is_night_shift_payment = fields.Boolean(
        string="Paiement Garde de Nuit",
        default=False,
        tracking=True,
    )
    notes = fields.Text(string="Note (Optionnelle)", tracking=True)
    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="Pièces Justificatives",
        help="Scanner de la pièce, reçu, etc.",
    )
    state = fields.Selection(
        [("draft", "Brouillon"), ("confirmed", "Confirmé")],
        string="Statut",
        default="confirmed",
        tracking=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("radiology.bank.operation")
                    or _("New")
                )
        return super().create(vals_list)

    @api.constrains("amount")
    def _check_amount(self):
        for operation in self:
            if operation.amount <= 0:
                raise ValidationError(
                    _("Le montant de l'opération doit être strictement positif.")
                )
