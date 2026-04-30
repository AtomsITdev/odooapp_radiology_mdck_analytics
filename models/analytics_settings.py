from odoo import api, fields, models


class RadiologyAnalyticsSettings(models.Model):
    _name = "radiology.analytics.settings"
    _description = "Radiology Analytics Settings"

    name = fields.Char(default="Configuration Statistiques", required=True)
    referring_commission_percentage = fields.Float(
        string="Pourcentage odooextra_sales_mdck_commission Prescripteur",
        default=0.0,
    )
    bank_commission_percentage = fields.Float(
        string="odooextra_sales_mdck_commission Transaction Banque (%)",
        default=1.32,
        help="Pourcentage preleve par la banque sur les paiements entrants.",
    )
    withholding_tax_percentage = fields.Float(
        string="Retenue à la source (%)",
        default=30.0,
        help="Pourcentage de retenue à la source sur les commissions des médecins.",
    )

    @api.model
    def get_active_settings(self):
        settings = self.search([], limit=1)
        if not settings:
            settings = self.create({"withholding_tax_percentage": 30.0})
        elif settings.withholding_tax_percentage == 0.0:
            settings.write({"withholding_tax_percentage": 30.0})
        return settings
