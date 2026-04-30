from odoo import fields, models


def _radiology_modality_selection(env):
    return env["product.template"]._fields["radiology_modality"].selection


class RadiologyModalityConfig(models.Model):
    _name = "radiology.modality.config"
    _description = "Radiology Modality odooextra_sales_mdck_commission Configuration"
    _order = "modality"
    _rec_name = "modality"

    modality = fields.Selection(
        selection=lambda self: _radiology_modality_selection(self.env),
        required=True,
        string="Modalite",
    )
    radiologist_commission_percentage = fields.Float(
        string="Pourcentage odooextra_sales_mdck_commission Radiologue",
        required=True,
        default=0.0,
    )

    _sql_constraints = [
        (
            "radiology_modality_config_unique",
            "unique(modality)",
            "Une configuration existe deja pour cette modalite.",
        )
    ]
