from odoo import models, fields, api, _

class RadiologyCashExpense(models.Model):
    _name = 'radiology.cash.expense'
    _description = 'Radiology Cash Expense'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(string='Référence', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    date = fields.Date(string='Date', required=True, default=fields.Date.context_today, tracking=True)
    
    type = fields.Selection([
        ('petty_cash', 'Petite Caisse'),
        ('supplies', 'Fournitures / Consommables'),
        ('maintenance', 'Maintenance / Réparation'),
        ('salary', 'Avance sur Salaire / Prime'),
        ('other', 'Autre Dépense')
    ], string='Catégorie', required=True, default='petty_cash', tracking=True)
    
    amount = fields.Monetary(string='Montant', required=True, tracking=True)
    currency_id = fields.Many2one('res.currency', string='Devise', default=lambda self: self.env.company.currency_id)
    
    description = fields.Text(string='Description / Motif', required=True, tracking=True)
    responsible_id = fields.Many2one('res.users', string='Responsable', default=lambda self: self.env.user, tracking=True)
    
    attachment_ids = fields.Many2many('ir.attachment', string='Pièces Justificatives (Factures, Reçus)')
    
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé')
    ], string='Statut', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('radiology.cash.expense') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_draft(self):
        self.write({'state': 'draft'})
