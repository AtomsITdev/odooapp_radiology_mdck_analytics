from collections import defaultdict

from odoo import api, fields, models


PROCEDURE_TYPES = {"examen"}
CONTRAST_TYPES = set()


class AccountMove(models.Model):
    _inherit = "account.move"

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
    referrer_id = fields.Many2one(
        "hr.employee",
        string="Medecin Prescripteur",
        related="referring_doctor_id",
        store=True,
        readonly=False,
        help="Champ legacy conserve pour compatibilite descendante.",
    )
    patient_sector = fields.Selection(
        [
            ("mutualiste", "Mutualiste"),
            ("prive", "Prive"),
        ],
        string="Secteur Patient",
        copy=False,
    )
    net_revenue = fields.Monetary(
        string="Revenu Net",
        compute="_compute_radiology_financials",
        store=True,
        currency_field="currency_id",
    )
    radiologist_commission_amount = fields.Monetary(
        string="odooextra_sales_mdck_commission Radiologue",
        compute="_compute_radiology_financials",
        store=True,
        currency_field="currency_id",
    )
    referring_commission_amount = fields.Monetary(
        string="odooextra_sales_mdck_commission Prescripteur",
        compute="_compute_radiology_financials",
        store=True,
        currency_field="currency_id",
    )
    primary_radiology_modality = fields.Selection(
        selection=lambda self: self.env["product.template"]._fields["radiology_modality"].selection,
        string="Modalite Principale",
        compute="_compute_radiology_financials",
        store=True,
    )
    modality_tags = fields.Char(
        string="Modalités",
        compute="_compute_radiology_financials",
        store=True,
    )

    def _get_sector_factor(self):
        self.ensure_one()
        return 0.7 if self._get_effective_patient_sector() == "mutualiste" else 1.0

    def _get_effective_patient_sector(self):
        self.ensure_one()
        return self.patient_sector or "mutualiste"

    def _register_hook(self):
        result = super()._register_hook()
        self._recompute_missing_sector_financials_once()
        return result

    def _recompute_missing_sector_financials_once(self):
        icp = self.env["ir.config_parameter"].sudo()
        recompute_flag = "odooapp_radiology_mdck_analytics.missing_sector_financials_recomputed"
        if icp.get_param(recompute_flag) == "1":
            return

        moves = self.sudo().search(
            [
                ("move_type", "=", "out_invoice"),
                ("patient_sector", "=", False),
            ]
        )
        if moves:
            field_names = [
                "net_revenue",
                "radiologist_commission_amount",
                "referring_commission_amount",
                "primary_radiology_modality",
            ]
            for field_name in field_names:
                self.env.add_to_compute(self._fields[field_name], moves)
            moves._recompute_recordset(field_names)

        icp.set_param(recompute_flag, "1")

    def _get_modality_percentage_map(self):
        configs = self.env["radiology.modality.config"].search([])
        return {
            config.modality: config.radiologist_commission_percentage
            for config in configs
            if config.modality
        }

    def _get_referring_percentage(self):
        settings = self.env["radiology.analytics.settings"].get_active_settings()
        return settings.referring_commission_percentage or 0.0

    @api.depends(
        "move_type",
        "amount_total_signed",
        "patient_sector",
        "invoice_line_ids.price_subtotal",
        "invoice_line_ids.product_id",
        "invoice_line_ids.display_type",
        "invoice_line_ids.product_id.product_tmpl_id.radiology_type",
        "invoice_line_ids.product_id.product_tmpl_id.radiology_modality",
    )
    def _compute_radiology_financials(self):
        modality_percentage_map = self._get_modality_percentage_map()
        referring_percentage = self._get_referring_percentage()

        for move in self:
            move.net_revenue = 0.0
            move.radiologist_commission_amount = 0.0
            move.referring_commission_amount = 0.0
            move.primary_radiology_modality = False
            move.modality_tags = False

            if move.move_type != "out_invoice":
                continue

            sector_factor = move._get_sector_factor()
            move.net_revenue = move.amount_total_signed * sector_factor

            procedure_totals = defaultdict(float)
            contrast_totals = defaultdict(float)
            modalities = set()

            for line in move.invoice_line_ids.filtered(
                lambda line: (not line.display_type or line.display_type == "product")
                and line.product_id
                and line.product_id.product_tmpl_id.is_radiology
                and line.product_id.product_tmpl_id.radiology_type == "examen"
            ):
                product_tmpl = line.product_id.product_tmpl_id
                modality = product_tmpl.radiology_modality
                if not modality:
                    continue
                modalities.add(modality)
                radiology_type = product_tmpl.radiology_type or "none"
                subtotal = line.price_subtotal

                if radiology_type in PROCEDURE_TYPES:
                    procedure_totals[modality] += subtotal
                elif radiology_type in CONTRAST_TYPES:
                    contrast_totals[modality] += subtotal

            modality_totals = {}
            for modality in set(procedure_totals) | set(contrast_totals):
                modality_totals[modality] = procedure_totals[modality] + contrast_totals[modality]

            if modality_totals:
                move.primary_radiology_modality = max(
                    modality_totals.items(), key=lambda item: item[1]
                )[0]

            if modalities:
                selection_dict = dict(
                    self.env["product.template"]._fields["radiology_modality"].selection
                )
                labels = sorted(
                    list(set(selection_dict.get(m) for m in modalities if m))
                )
                move.modality_tags = ", ".join(labels)

            radiologist_commission = 0.0
            for modality, total in modality_totals.items():
                percentage = modality_percentage_map.get(modality, 0.0)
                radiologist_commission += (total * sector_factor) * (percentage / 100.0)

            referring_base = sum(procedure_totals.values()) * sector_factor
            referring_commission = referring_base * (referring_percentage / 100.0)

            move.radiologist_commission_amount = radiologist_commission
            move.referring_commission_amount = referring_commission
