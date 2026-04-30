from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RadiologyCashMotif(models.Model):
    _name = "radiology.cash.motif"
    _description = "Caisse Operation Motif"

    name = fields.Char(string="Motif", required=True)
    operation_type = fields.Selection(
        [("deposit", "Dépôt"), ("withdrawal", "Retrait")],
        string="Type Préféré",
        help="Type d'opération par défaut pour ce motif (optionnel).",
    )
    is_virement_motif = fields.Boolean("Est un motif de virement", default=False)

    _sql_constraints = [("name_uniq", "unique (name)", "Ce motif existe déjà !")]

    @api.constrains("is_virement_motif")
    def _check_virement_unique(self):
        for motif in self:
            if motif.is_virement_motif:
                other_virement = self.search(
                    [("is_virement_motif", "=", True), ("id", "!=", motif.id)]
                )
                if other_virement:
                    raise ValidationError(
                        _("Il ne peut y avoir qu'un seul motif marqué comme virement.")
                    )

    def write(self, vals):
        res = super().write(vals)
        if 'is_virement_motif' in vals:
            for motif in self:
                ops = self.env['radiology.cash.operation'].search([('motif_id', '=', motif.id)])
                # Use sudo() to ensure related stored field can be written if restricted
                ops.sudo().write({'is_virement': motif.is_virement_motif})
        return res


class RadiologyCashOperation(models.Model):
    _name = "radiology.cash.operation"
    _description = "Caisse Operation"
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
        "radiology.cash.motif",
        string="Motif",
        required=True,
        tracking=True,
    )
    is_virement = fields.Boolean(
        string="Est un virement",
        related="motif_id.is_virement_motif",
        store=True,
        readonly=True,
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
                    self.env["ir.sequence"].next_by_code("radiology.cash.operation")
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
