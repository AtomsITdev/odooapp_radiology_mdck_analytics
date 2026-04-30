from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    radiologist_id = fields.Many2one(
        "hr.employee",
        string="Radiologue",
        copy=False,
        domain=[("is_radiologue", "=", True)],
    )
    referring_doctor_id = fields.Many2one(
        "hr.employee",
        string="Medecin Prescripteur",
        copy=False,
        domain=[("is_referring_doctor", "=", True)],
    )
    technician_id = fields.Many2one(
        "hr.employee",
        string="Technicien",
        copy=False,
    )
    patient_sector = fields.Selection(
        [
            ("mutualiste", "Mutualiste"),
            ("prive", "Prive"),
        ],
        string="Secteur Patient",
        copy=False,
    )
    modality_tags = fields.Char(
        string="Modalités",
        compute="_compute_modality_tags",
        store=True,
    )

    @api.depends("order_line.product_id.product_tmpl_id.radiology_modality")
    def _compute_modality_tags(self):
        for order in self:
            modalities = order.order_line.mapped(
                "product_id.product_tmpl_id.radiology_modality"
            )
            selection_dict = dict(
                self.env["product.template"]._fields["radiology_modality"].selection
            )
            labels = sorted(
                list(set(selection_dict.get(m) for m in modalities if m))
            )
            order.modality_tags = ", ".join(labels)

    def _prepare_invoice(self):
        invoice_vals = super()._prepare_invoice()
        invoice_vals.update(
            {
                "radiologist_id": self.radiologist_id.id,
                "referring_doctor_id": self.referring_doctor_id.id,
                "technician_id": self.technician_id.id,
                "patient_sector": self.patient_sector,
                "modality_tags": self.modality_tags,
            }
        )
        return invoice_vals
