from odoo import api, fields, models


class RadiologyOverviewReport(models.AbstractModel):
    """
    AbstractModel required by Odoo's QWeb report engine.
    Name convention: report.<module>.<template_id>
    """
    _name = "report.odooapp_radiology_mdck_analytics.report_overview"
    _description = "Radiology Overview Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        dashboard = self.env["radiology.analytics.dashboard"]

        period = data.get("period", "this_month")
        date_start = data.get("date_start") or None
        date_end = data.get("date_end") or None
        modality_id = data.get("modality_id") or None
        patient_sector = data.get("patient_sector") or None
        referring_doctor_id = data.get("referring_doctor_id") or None
        radiologist_id = data.get("radiologist_id") or None
        granularity = data.get("granularity", "daily")

        # Resolve exact date range from period key
        start_date, end_date = dashboard._get_date_range(
            period, date_start=date_start, date_end=date_end
        )
        period_label = dashboard._get_period_label(period)

        # Build move domain and fetch invoices (same logic as get_dashboard_data)
        product_template = self.env["product.template"]
        template_fields = product_template.fields_get(["radiology_modality"])
        modality_selection = template_fields.get("radiology_modality", {}).get("selection", [])
        modalities_dict = dict(modality_selection)

        move_domain = dashboard._build_move_domain(
            start_date,
            end_date,
            radiologist_id=int(radiologist_id) if radiologist_id else None,
            referring_doctor_id=int(referring_doctor_id) if referring_doctor_id else None,
            patient_sector=patient_sector,
            include_refunds=True,
        )
        # Ensure company context is explicitly added and bypassed sudo for wkhtmltopdf issues
        move_domain.append(("company_id", "=", self.env.company.id))
        moves = self.env["account.move"].sudo().search(move_domain)
        moves = dashboard._filter_moves_by_modality(moves, modality_id)

        # Compute summary (full list, NOT capped at 5)
        radiology_summary = dashboard._build_radiology_summary(
            moves, modalities_dict, modality_id=modality_id
        )
        totals = radiology_summary["totals"]

        # Full modality breakdown (uncapped)
        total_ca = totals["ca"]
        full_modality_data = dashboard._get_modality_data(moves, total_ca, modalities_dict, modality_id=modality_id)

        # Evolution series for the period
        evo_labels, evo_values = dashboard._get_radiology_evolution_series(
            moves, start_date, end_date, granularity=granularity, modality_id=modality_id
        )
        max_evo_value = max(evo_values) if evo_values else 0

        # Active filter labels (for display in header)
        modality_label = modalities_dict.get(modality_id, "") if modality_id else ""
        sector_label = {"mutualiste": "Mutualiste", "prive": "Privé"}.get(patient_sector, "")

        referrer_name = ""
        if referring_doctor_id:
            emp = self.env["hr.employee"].browse(int(referring_doctor_id))
            referrer_name = emp.name if emp.exists() else ""

        return {
            "company": self.env.company,
            "period_label": period_label,
            "date_from": start_date,
            "date_to": end_date,
            "print_date": fields.Datetime.now(),
            "kpis": [
                {
                    "label": "CA TOTAL",
                    "value": total_ca,
                    "color": "#13699b",
                },
                {
                    "label": "PAIEMENTS",
                    "value": totals["paid"],
                    "color": "#3fbca6",
                },
                {
                    "label": "RESTE À RECOUVRER",
                    "value": totals["due"],
                    "color": "#714b67",
                },
            ],
            "modality_data": full_modality_data,
            "evo_labels": evo_labels,
            "evo_values": evo_values,
            "max_evo_value": max_evo_value,
            "totals": totals,
            "filters": {
                "modality": modality_label,
                "sector": sector_label,
                "referrer": referrer_name,
            },
        }
