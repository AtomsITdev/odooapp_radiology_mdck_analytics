from odoo import api, fields, models

class RadiologyNightShiftConfig(models.Model):
    _name = "radiology.night_shift.config"
    _description = "Configuration des Gardes de Nuit"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    type = fields.Selection([
        ('modality', 'Par Modalité'),
        ('custom', 'Libellé Personnalisé')
    ], string="Type", required=True, default='modality')

    modality = fields.Selection(
        selection=lambda self: self.env["product.template"]._fields["radiology_modality"].selection,
        string="Modalité"
    )
    label = fields.Char(string="Libellé (ex: Gardien)")
    amount = fields.Float(string="Montant (DH)",     required=True, default=0.0)

    @api.depends('type', 'modality', 'label')
    def _compute_display_name(self):
        for record in self:
            if record.type == 'modality':
                name = dict(self._fields['modality'].selection(self)).get(record.modality, record.modality)
            else:
                name = record.label or "Sans Libellé"
            record.display_name = name

class RadiologyNightShiftOperation(models.Model):
    _name = "radiology.night_shift.operation"
    _description = "Opération de Garde de Nuit"
    _order = "date desc, id desc"

    personnel_id = fields.Many2one("hr.employee", string="Personnel", required=True)
    config_id = fields.Many2one("radiology.night_shift.config", string="Type de Garde", required=True)
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today)
    amount = fields.Float(string="Montant", compute="_compute_amount", store=True)
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé'),
        ('paid', 'Payé')
    ], string="Statut", required=True, default='confirmed')
    notes = fields.Text(string="Notes")

    @api.depends('config_id')
    def _compute_amount(self):
        for record in self:
            record.amount = record.config_id.amount if record.config_id else 0.0

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_draft(self):
        self.write({'state': 'draft'})
