from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    is_radiologue = fields.Boolean(string="Radiologue", default=False, index=True)
    is_referring_doctor = fields.Boolean(
        string="Medecin prescripteur",
        default=False,
        index=True,
    )
