from odoo import api, fields, models


class RadiologyCommissionReport(models.AbstractModel):
    _name = "report.odooapp_radiology_mdck_analytics.report_commissions"
    _description = "Radiology odooextra_sales_mdck_commission Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        dashboard = self.env["radiology.analytics.dashboard"]

        period = data.get("period", "this_month")
        date_start = data.get("date_start") or None
        date_end = data.get("date_end") or None
        radiologist_id = data.get("radiologist_id") or None
        modality_id = data.get("modality_id") or None
        patient_sector = data.get("patient_sector") or None

        # Resolve exact date range
        start_date, end_date = dashboard._get_date_range(
            period, date_start=date_start, date_end=date_end
        )
        period_label = dashboard._get_period_label(period)

        # Get modality selection
        product_template = self.env["product.template"]
        template_fields = product_template.fields_get(["radiology_modality"])
        modality_selection = template_fields.get("radiology_modality", {}).get("selection", [])
        modalities_dict = dict(modality_selection)

        # Build domain
        move_domain = dashboard._build_move_domain(
            start_date,
            end_date,
            radiologist_id=int(radiologist_id) if radiologist_id else None,
            include_refunds=True,
        )
        move_domain.append(("company_id", "=", self.env.company.id))
        moves = self.env["account.move"].sudo().search(move_domain)

        # Apply sector filter if provided
        if patient_sector:
            moves = moves.filtered(lambda m: m.patient_sector == patient_sector)

        # Get commissions data
        commissions_data = dashboard._get_commissions_data(
            moves, 
            modalities_dict, 
            modality_id=modality_id,
            start_date=start_date,
            end_date=end_date
        )

        # Active filter labels
        modality_label = modalities_dict.get(modality_id, "") if modality_id else ""
        sector_label = {"mutualiste": "Mutualiste", "prive": "Privé"}.get(patient_sector, "")
        radiologist_name = ""
        if radiologist_id:
            emp = self.env["hr.employee"].browse(int(radiologist_id))
            radiologist_name = emp.name if emp.exists() else ""

        return {
            "company": self.env.company,
            "period_label": period_label,
            "date_from": start_date,
            "date_to": end_date,
            "print_date": fields.Datetime.now(),
            "data": commissions_data,
            "filters": {
                "modality": modality_label,
                "sector": sector_label,
                "radiologist": radiologist_name,
            },
        }
