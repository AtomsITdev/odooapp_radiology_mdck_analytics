from datetime import timedelta

import babel
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _


class RadiologyAnalyticsDashboard(models.AbstractModel):
    _name = "radiology.analytics.dashboard"
    _description = "Radiology Analytics Dashboard"

    def _get_date_range(self, period, date_start=None, date_end=None):
        today = fields.Date.context_today(self)
        if period == "custom" and date_start and date_end:
            return fields.Date.to_date(date_start), fields.Date.to_date(date_end)
        if period == "today":
            return today, today
        if period == "yesterday":
            yesterday = fields.Date.subtract(today, days=1)
            return yesterday, yesterday
        if period in ("week", "this_week"):
            start_week = today - timedelta(days=today.weekday())
            return start_week, start_week + timedelta(days=6)
        if period in ("month", "this_month"):
            # End at today — month may still be ongoing
            return today.replace(day=1), today
        if period == "last_month":
            last_month_end = today.replace(day=1) - timedelta(days=1)
            last_month_start = last_month_end.replace(day=1)
            return last_month_start, last_month_end
        if period == "3_months":
            # 1st day of 3 months ago until today
            return (today + relativedelta(months=-2, day=1)), today
        if period == "year":
            # Jan 1 of this year until today — year may still be ongoing
            return today.replace(month=1, day=1), today
        if period == "last_year":
            prev_year = today.year - 1
            return today.replace(year=prev_year, month=1, day=1), today.replace(year=prev_year, month=12, day=31)
        if period == "all":
            return fields.Date.from_string("2000-01-01"), today
        return today, today

    def _get_prev_date_range(self, period, start_date, end_date):
        if period == "custom":
            delta = (end_date - start_date).days + 1
            prev_end = start_date - timedelta(days=1)
            prev_start = prev_end - timedelta(days=delta - 1)
            return prev_start, prev_end

        today = fields.Date.context_today(self)
        if period == "today":
            yesterday = fields.Date.subtract(today, days=1)
            return yesterday, yesterday
        if period == "yesterday":
            day_before = fields.Date.subtract(today, days=2)
            return day_before, day_before
        if period == "last_2_days":
            return fields.Date.subtract(today, days=3), fields.Date.subtract(today, days=2)
        if period in ("week", "this_week"):
            prev_start = start_date - timedelta(days=7)
            return prev_start, prev_start + timedelta(days=6)
        if period in ("month", "this_month"):
            prev_start = start_date - relativedelta(months=1)
            prev_end = start_date - timedelta(days=1)
            return prev_start, prev_end
        if period == "3_months":
            prev_start = start_date - relativedelta(months=3)
            prev_end = start_date - timedelta(days=1)
            return prev_start, prev_end
        if period == "year":
            prev_start = start_date - relativedelta(years=1)
            return prev_start.replace(month=1, day=1), prev_start.replace(month=12, day=31)
        if period == "last_month":
            # Previous comparison = 2 months ago
            prev_end = start_date - timedelta(days=1)
            prev_start = prev_end.replace(day=1)
            return prev_start, prev_end
        if period == "last_year":
            prev_year = start_date.year - 1
            return start_date.replace(year=prev_year, month=1, day=1), start_date.replace(year=prev_year, month=12, day=31)
        return fields.Date.subtract(today, days=1), fields.Date.subtract(today, days=1)

    def _get_period_label(self, period):
        return {
            "today": "Aujourd'hui",
            "yesterday": "Hier",
            "week": "Cette semaine",
            "this_week": "Cette semaine",
            "month": "Ce mois",
            "this_month": "Ce mois",
            "last_month": "Mois dernier",
            "3_months": "3 derniers mois",
            "year": "Cette année",
            "last_year": "Année dernière",
            "custom": "Période personnalisée",
            "all": "Tout l'historique",
        }.get(period, "Période actuelle")

    def _format_date_label(self, date_value):
        return date_value.strftime("%d/%m/%Y") if date_value else ""

    def _get_payment_kpi_meta(self, period, start_date, end_date):
        if period == "today":
            return "Paiements enregistres aujourd'hui", ""
        if period == "yesterday":
            return "Paiements enregistres hier", ""
        if period == "custom":
            return (
                "Paiements enregistres",
                f"{self._format_date_label(start_date)} - {self._format_date_label(end_date)}",
            )
        return "Paiements enregistres", self._get_period_label(period)

    def _iter_eligible_radiology_lines(self, move, modality_id=None):
        eligible_types = {"examen"}
        sign = -1.0 if move.move_type == "out_refund" else 1.0
        for line in move.invoice_line_ids.filtered(
            lambda entry: (not entry.display_type or entry.display_type == "product")
            and entry.product_id
            and entry.product_id.product_tmpl_id.is_radiology
            and (entry.product_id.product_tmpl_id.radiology_type or "none") in eligible_types
        ):
            modality = line.product_id.product_tmpl_id.radiology_modality
            if not modality:
                continue
            if modality_id and modality != modality_id:
                continue
            yield line, modality, sign

    def _build_radiology_summary(self, moves, modalities_dict, modality_id=None, show_breakdown=True):
        modality_configs = self.env["radiology.modality.config"].search([])
        modality_percentages = {
            config.modality: (config.radiologist_commission_percentage or 0.0) / 100.0
            for config in modality_configs
            if config.modality
        }
        modality_order = {key: index for index, key in enumerate(modalities_dict.keys())}
        rows_map = {}

        for move in moves:
            payment_ratio = self._get_invoice_payment_ratio(move)
            sector = move._get_effective_patient_sector()
            radiologist = move.radiologist_id
            
            for line, modality, sign in self._iter_eligible_radiology_lines(
                move, modality_id=modality_id
            ):
                subtotal = (line.price_subtotal or 0.0) * sign
                
                # Modality Row (Parent)
                mod_row = rows_map.setdefault(
                    modality,
                    {
                        "modality_key": modality,
                        "label": modalities_dict.get(modality, modality or "Autre"),
                        "rate": modality_percentages.get(modality, 0.0) * 100.0,
                        "exams": 0,
                        "ca": 0.0,
                        "mutu": 0.0,
                        "prive": 0.0,
                        "paid": 0.0,
                        "due": 0.0,
                        "commission_mutuelle": 0.0,
                        "commission_privee": 0.0,
                        "total_commission": 0.0,
                        "is_modality": True,
                        "radiologists": {}
                    },
                )

                mod_row["exams"] += 1
                mod_row["ca"] += subtotal
                mod_row["paid"] += subtotal * payment_ratio
                mod_row["due"] += subtotal * (1.0 - payment_ratio)

                commission_rate = modality_percentages.get(modality, 0.0)
                comm_amount = subtotal * commission_rate
                if sector == "mutualiste":
                    mod_row["mutu"] += subtotal
                    mod_row["commission_mutuelle"] += comm_amount
                else:
                    mod_row["prive"] += subtotal
                    mod_row["commission_privee"] += comm_amount

                # Radiologist Row (Child)
                if show_breakdown and radiologist:
                    rad_row = mod_row["radiologists"].setdefault(
                        radiologist.id,
                        {
                            "id": radiologist.id,
                            "modality_key": modality,
                            "name": radiologist.name,
                            "exams": 0,
                            "ca": 0.0,
                            "mutu": 0.0,
                            "prive": 0.0,
                            "paid": 0.0,
                            "due": 0.0,
                            "rate": modality_percentages.get(modality, 0.0) * 100.0,
                            "total_commission": 0.0,
                            "mutu_commission": 0.0,
                            "prive_commission": 0.0,
                            "is_radiologist": True
                        }
                    )
                    rad_row["exams"] += 1
                    rad_row["ca"] += subtotal
                    rad_row["paid"] += subtotal * payment_ratio
                    rad_row["due"] += subtotal * (1.0 - payment_ratio)
                    rad_row["total_commission"] += comm_amount
                    if sector == "mutualiste":
                        rad_row["mutu"] += subtotal
                        rad_row["mutu_commission"] += comm_amount
                    else:
                        rad_row["prive"] += subtotal
                        rad_row["prive_commission"] += comm_amount

        rows = []
        for mod_key in sorted(rows_map.keys(), key=lambda k: modality_order.get(k, 999)):
            mod_row = rows_map[mod_key]
            mod_row["total_commission"] = mod_row["commission_mutuelle"] + mod_row["commission_privee"]
            
            rad_dicts = list(mod_row["radiologists"].values())
            
            # Smart Flattening: If modality has only ONE radiologist, merge them.
            if show_breakdown and len(rad_dicts) == 1:
                rad = rad_dicts[0]
                mod_row["label"] = f"{mod_row['label']} ({rad['name']})"
                mod_row["id"] = rad["id"]
                rows.append(mod_row)
            else:
                rows.append(mod_row)
                if show_breakdown and rad_dicts:
                    rad_dicts.sort(key=lambda x: x["name"])
                    for rad in rad_dicts:
                        rows.append(rad)
            
            # Cleanup
            mod_row.pop("radiologists", None)

        totals = {
            "exams": sum(row["exams"] for row in rows if row.get("is_modality")),
            "ca": sum(row["ca"] for row in rows if row.get("is_modality")),
            "mutu": sum(row["mutu"] for row in rows if row.get("is_modality")),
            "prive": sum(row["prive"] for row in rows if row.get("is_modality")),
            "paid": sum(row["paid"] for row in rows if row.get("is_modality")),
            "due": sum(row["due"] for row in rows if row.get("is_modality")),
            "commission_mutuelle": sum(row["commission_mutuelle"] for row in rows if row.get("is_modality")),
            "commission_privee": sum(row["commission_privee"] for row in rows if row.get("is_modality")),
            "total_commission": sum(row["total_commission"] for row in rows if row.get("is_modality")),
        }
        return {"rows": rows, "totals": totals}

    def _get_modality_data(self, moves, total_ca, modalities_dict, modality_id=None):
        # Optimized to use moves directly
        modality_data = []
        colors = ["#13699b", "#1cbed4", "#28A745", "#E67E22", "#9B59B6"]
        
        mod_stats = {}
        for move in moves:
            for line, modality, sign in self._iter_eligible_radiology_lines(move, modality_id=modality_id):
                stats = mod_stats.setdefault(modality, {"ca": 0.0, "exams": 0})
                stats["ca"] += (line.price_subtotal * sign)
                stats["exams"] += 1
        
        sorted_mods = sorted(mod_stats.items(), key=lambda x: x[1]["ca"], reverse=True)
        for index, (mod, stats) in enumerate(sorted_mods):
            ca = stats["ca"]
            modality_data.append({
                "name": modalities_dict.get(mod, mod or "Autre"),
                "ca": ca,
                "part": round((ca / total_ca * 100), 2) if total_ca else 0,
                "exams": stats["exams"],
                "color": colors[index % len(colors)],
            })
        return modality_data

    def _get_evolution_series(self, moves, start_date, end_date):
        labels = []
        values = []
        days = (end_date - start_date).days + 1
        if days <= 7:
            for index in range(days):
                current_date = fields.Date.add(start_date, days=index)
                labels.append(current_date.strftime("%d/%m"))
                values.append(
                    sum(
                        moves.filtered(lambda move, d=current_date: move.invoice_date == d).mapped(
                            "amount_total_signed"
                        )
                    )
                )
            return labels, values

        current = start_date.replace(day=1)
        while current <= end_date:
            month_end = (current + relativedelta(months=1, day=1)) - timedelta(days=1)
            labels.append(
                babel.dates.format_date(
                    date=current,
                    format="MMM",
                    locale=self.env.context.get("lang") or "fr_FR",
                ).lower()
            )
            values.append(
                sum(
                    moves.filtered(
                        lambda move, s=current, e=month_end: s <= move.invoice_date <= e
                    ).mapped("amount_total_signed")
                )
            )
            current = current + relativedelta(months=1)
        return labels, values

    def _get_field_series(self, moves, start_date, end_date, field_name):
        labels = []
        values = []
        days = (end_date - start_date).days + 1
        if days <= 7:
            for index in range(days):
                current_date = fields.Date.add(start_date, days=index)
                labels.append(current_date.strftime("%d/%m"))
                values.append(
                    sum(
                        moves.filtered(lambda move, d=current_date: move.invoice_date == d).mapped(
                            field_name
                        )
                    )
                )
            return labels, values

        current = start_date.replace(day=1)
        while current <= end_date:
            month_end = (current + relativedelta(months=1, day=1)) - timedelta(days=1)
            labels.append(
                babel.dates.format_date(
                    date=current,
                    format="MMM",
                    locale=self.env.context.get("lang") or "fr_FR",
                ).lower()
            )
            values.append(
                sum(
                    moves.filtered(
                        lambda move, s=current, e=month_end: s <= move.invoice_date <= e
                    ).mapped(field_name)
                )
            )
            current = current + relativedelta(months=1)
        return labels, values

    def _normalize_granularity(self, granularity):
        allowed = {"daily", "weekly", "monthly", "yearly"}
        return granularity if granularity in allowed else "daily"

    def _align_granularity_start(self, date_value, granularity):
        if granularity == "weekly":
            return date_value - timedelta(days=date_value.weekday())
        if granularity == "monthly":
            return date_value.replace(day=1)
        if granularity == "yearly":
            return date_value.replace(month=1, day=1)
        return date_value

    def _next_granularity_start(self, date_value, granularity):
        if granularity == "daily":
            return date_value + timedelta(days=1)
        if granularity == "weekly":
            return date_value + timedelta(days=7)
        if granularity == "monthly":
            return date_value + relativedelta(months=1)
        if granularity == "yearly":
            return date_value + relativedelta(years=1)
        return date_value + timedelta(days=1)

    def _format_granularity_label(self, bucket_start, bucket_end, granularity):
        if granularity == "daily":
            return bucket_start.strftime("%d/%m")
        if granularity == "weekly":
            return f"{bucket_start.strftime('%d/%m')} - {bucket_end.strftime('%d/%m')}"
        if granularity == "monthly":
            return babel.dates.format_date(
                date=bucket_start,
                format="MMM yy",
                locale=self.env.context.get("lang") or "fr_FR",
            ).lower()
        if granularity == "yearly":
            return str(bucket_start.year)
        return bucket_start.strftime("%d/%m")

    def _get_radiology_evolution_series(
        self, moves, start_date, end_date, granularity="daily", modality_id=None
    ):
        labels = []
        values = []

        granularity = self._normalize_granularity(granularity)
        current = self._align_granularity_start(start_date, granularity)
        while current <= end_date:
            next_period_start = self._next_granularity_start(current, granularity)
            bucket_start = max(current, start_date)
            bucket_end = min(next_period_start - timedelta(days=1), end_date)

            labels.append(
                self._format_granularity_label(bucket_start, bucket_end, granularity)
            )
            bucket_value = 0.0
            bucket_moves = moves.filtered(
                lambda move, s=bucket_start, e=bucket_end: s <= move.invoice_date <= e
            )
            for move in bucket_moves:
                for line, _modality, sign in self._iter_eligible_radiology_lines(
                    move, modality_id=modality_id
                ):
                    bucket_value += (line.price_subtotal or 0.0) * sign
            values.append(bucket_value)
            current = next_period_start

        return labels, values

    def _build_move_domain(
        self,
        start_date,
        end_date,
        radiologist_id=None,
        referring_doctor_id=None,
        patient_sector=None,
        include_refunds=False,
    ):
        domain = [
            ("invoice_date", ">=", start_date),
            ("invoice_date", "<=", end_date),
            ("move_type", "in", ("out_invoice", "out_refund"))
            if include_refunds
            else ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
        ]
        if radiologist_id:
            domain.append(("radiologist_id", "=", int(radiologist_id)))
        if referring_doctor_id:
            domain.append(("referring_doctor_id", "=", int(referring_doctor_id)))
        if patient_sector:
            domain.append(("patient_sector", "=", patient_sector))
        return domain

    def _filter_moves_by_modality(self, moves, modality_id):
        if not modality_id or not moves:
            return moves
        move_lines = self.env["account.move.line"].search(
            [
                ("move_id", "in", moves.ids),
                ("product_id.product_tmpl_id.radiology_modality", "=", modality_id),
            ]
        )
        return move_lines.mapped("move_id")

    def _get_invoice_payment_ratio(self, move):
        total_amount = abs(move.amount_total_signed or 0.0)
        if not total_amount:
            return 0.0

        paid_amount = abs((move.amount_total_signed or 0.0) - (move.amount_residual_signed or 0.0))
        return max(0.0, min(1.0, paid_amount / total_amount))

    def _get_commissions_data(self, moves, modalities_dict, modality_id=None, start_date=None, end_date=None):
        summary = self._build_radiology_summary(
            moves, modalities_dict, modality_id=modality_id
        )
        rows = summary["rows"]
        totals = summary["totals"]
        
        settings = self.env["radiology.analytics.settings"].get_active_settings()
        ras_rate = (settings.withholding_tax_percentage or 0.0) / 100.0

        # Advanced Feature: Calculate Advances and Rollovers
        radiologist_id = self.env.context.get('radiologist_id')
        start_date = start_date or self.env.context.get('start_date')
        end_date = end_date or self.env.context.get('end_date')
        
        past_excess_by_id = {}
        start_of_year = start_date.replace(month=1, day=1) if start_date else None
        
        if start_date and start_of_year and start_date > start_of_year:
            past_move_domain = self._build_move_domain(
                start_of_year,
                start_date - timedelta(days=1),
                radiologist_id=radiologist_id,
                include_refunds=True,
            )
            past_moves = self.env["account.move"].search(past_move_domain)
            past_summary = self._build_radiology_summary(
                past_moves, modalities_dict, modality_id=modality_id
            )
            past_rows = past_summary.get("rows", [])
            
            past_earnings_by_id = {}
            for row in past_rows:
                if row.get('is_radiologist'):
                    rid = row.get('id')
                    past_earnings_by_id[rid] = past_earnings_by_id.get(rid, 0.0) + (row.get('total_commission', 0.0) * (1.0 - ras_rate))
                elif row.get('is_modality') and row.get('id'):
                    rid = row.get('id')
                    past_earnings_by_id[rid] = past_earnings_by_id.get(rid, 0.0) + (row.get('total_commission', 0.0) * (1.0 - ras_rate))
            
            past_payments_by_id = {}
            past_op_domain = [
                ('is_commission_payment', '=', True),
                ('operation_type', '=', 'withdrawal'),
                ('state', '=', 'confirmed'),
                ('date', '>=', start_of_year),
                ('date', '<', start_date),
            ]
            if radiologist_id:
                past_op_domain.append(('radiologist_id', '=', int(radiologist_id)))
                
            past_cash_ops = self.env['radiology.cash.operation'].search(past_op_domain)
            for op in past_cash_ops:
                rid = op.radiologist_id.id
                past_payments_by_id[rid] = past_payments_by_id.get(rid, 0.0) + (op.amount or 0.0)
                
            past_bank_ops = self.env['radiology.bank.operation'].search(past_op_domain)
            for op in past_bank_ops:
                rid = op.radiologist_id.id
                past_payments_by_id[rid] = past_payments_by_id.get(rid, 0.0) + (op.amount or 0.0)
                
            for rid in set(list(past_earnings_by_id.keys()) + list(past_payments_by_id.keys())):
                earn = past_earnings_by_id.get(rid, 0.0)
                pay = past_payments_by_id.get(rid, 0.0)
                past_excess_by_id[rid] = max(0.0, pay - earn)

        advances_total = 0.0
        payment_history = []
        advances_by_radiologist = {}
        advances_by_id = {}
        
        op_domain = [
            ('is_commission_payment', '=', True),
            ('operation_type', '=', 'withdrawal'),
            ('state', '=', 'confirmed'),
        ]
        if radiologist_id:
            op_domain.append(('radiologist_id', '=', int(radiologist_id)))
        if start_date and end_date:
            op_domain.extend([('date', '>=', start_date), ('date', '<=', end_date)])
        
        cash_ops = self.env['radiology.cash.operation'].search(op_domain)
        for op in cash_ops:
            name = op.radiologist_id.name or "Sans Nom"
            rid = op.radiologist_id.id
            amount = op.amount or 0.0
            advances_by_radiologist[name] = advances_by_radiologist.get(name, 0.0) + amount
            advances_by_id[rid] = advances_by_id.get(rid, 0.0) + amount
            payment_history.append({'date': op.date, 'type': 'Caisse', 'ref': op.name, 'amount': amount})
        
        bank_ops = self.env['radiology.bank.operation'].search(op_domain)
        for op in bank_ops:
            name = op.radiologist_id.name or "Sans Nom"
            rid = op.radiologist_id.id
            amount = op.amount or 0.0
            advances_by_radiologist[name] = advances_by_radiologist.get(name, 0.0) + amount
            advances_by_id[rid] = advances_by_id.get(rid, 0.0) + amount
            payment_history.append({'date': op.date, 'type': 'Banque', 'ref': op.name, 'amount': amount})
        
        payment_history.sort(key=lambda x: x['date'], reverse=True)
        advances_breakdown = [{"name": k, "amount": v} for k, v in advances_by_radiologist.items()]

        # Calculate Current Period Net odooextra_sales_mdck_commission per Radiologist
        total_rad_net = {}
        for row in rows:
            if row.get('is_radiologist'):
                rid = row.get('id')
                total_rad_net[rid] = total_rad_net.get(rid, 0.0) + (row.get('total_commission', 0.0) * (1.0 - ras_rate))
            elif row.get('is_modality') and row.get('id'):
                rid = row.get('id')
                total_rad_net[rid] = total_rad_net.get(rid, 0.0) + (row.get('total_commission', 0.0) * (1.0 - ras_rate))

        # Inject advances and net commissions into rows
        assigned_advances = set()
        delta_days = (end_date - start_date).days + 1 if start_date and end_date else 0
        
        for row in rows:
            rid = row.get('id')
            gross = row.get('total_commission', 0.0)
            row['comm_gross'] = gross
            ras_amount = gross * ras_rate
            row['comm_ras'] = ras_amount
            net_after_tax = gross - ras_amount
            row['comm_net'] = net_after_tax
            
            if rid and rid not in assigned_advances:
                total_avail_advance = past_excess_by_id.get(rid, 0.0) + advances_by_id.get(rid, 0.0)
                if delta_days > 0 and delta_days <= 31:
                    row_advance = min(total_rad_net.get(rid, 0.0), total_avail_advance)
                else:
                    row_advance = total_avail_advance
                assigned_advances.add(rid)
            else:
                row_advance = 0.0
                
            row['advance'] = row_advance
            row['comm_solde'] = net_after_tax - row_advance

        # Second pass: ensure modality parent rows sum up their children correctly
        current_mod_row = None
        for row in rows:
            if row.get('is_modality'):
                if not row.get('id'):
                    current_mod_row = row
                    current_mod_row['advance'] = 0.0
                    current_mod_row['comm_gross'] = 0.0
                    current_mod_row['comm_ras'] = 0.0
                    current_mod_row['comm_net'] = 0.0
                    current_mod_row['comm_solde'] = 0.0
            elif row.get('is_radiologist') and current_mod_row:
                current_mod_row['comm_gross'] += row.get('comm_gross', 0.0)
                current_mod_row['comm_ras'] += row.get('comm_ras', 0.0)
                current_mod_row['comm_net'] += row.get('comm_net', 0.0)
                current_mod_row['advance'] += row.get('advance', 0.0)
                current_mod_row['comm_solde'] += row.get('comm_solde', 0.0)

        # Totals
        totals["comm_gross"] = sum(row["comm_gross"] for row in rows if row.get("is_modality"))
        totals["comm_ras"] = sum(row["comm_ras"] for row in rows if row.get("is_modality"))
        totals["comm_net"] = sum(row["comm_net"] for row in rows if row.get("is_modality"))
        totals["advances"] = sum(row["advance"] for row in rows if row.get("is_radiologist") or (row.get("is_modality") and row.get("id")))
        totals["comm_solde"] = totals["comm_net"] - totals["advances"]

        # Let's re-calculate cleanly to avoid row-iteration bugs
        rad_stats = {}
        for row in rows:
            if row.get('is_radiologist'):
                rid = row.get('id')
                name = row.get('name')
                if rid not in rad_stats:
                    rad_stats[rid] = {'id': rid, 'name': name, 'comm_net': 0.0}
                rad_stats[rid]['comm_net'] += row.get('comm_net', 0.0)
            elif row.get('is_modality') and row.get('id'): # Flat modality row (merged)
                rid = row.get('id')
                full_label = row.get('label')
                name = full_label.split(' (')[1].replace(')', '') if ' (' in full_label else 'Radiologue'
                if rid not in rad_stats:
                    rad_stats[rid] = {'id': rid, 'name': name, 'comm_net': 0.0}
                rad_stats[rid]['comm_net'] += row.get('comm_net', 0.0)
                
        radiologist_summary = []
        for rid, stats in rad_stats.items():
            total_avail_advance = past_excess_by_id.get(rid, 0.0) + advances_by_id.get(rid, 0.0)
            if delta_days > 0 and delta_days <= 31:
                stats['advance'] = min(stats['comm_net'], total_avail_advance)
            else:
                stats['advance'] = total_avail_advance
                
            stats['solde'] = stats['comm_net'] - stats['advance']
            radiologist_summary.append(stats)
            
        radiologist_summary.sort(key=lambda x: x['name'])

        return {
            "advances_breakdown": advances_breakdown,
            "radiologist_summary": radiologist_summary,
            "kpis": [
                {
                    "type": "ca_total",
                    "label": "CA Total",
                    "value": totals["ca"],
                    "currency": "DH",
                    "color": "blue",
                    "res_model": "account.move",
                },
                {
                    "type": "comm_gross",
                    "label": "odooextra_sales_mdck_commission Brut",
                    "value": totals["comm_gross"],
                    "currency": "DH",
                    "color": "purple",
                    "res_model": "account.move",
                },
                {
                    "type": "comm_ras",
                    "label": "R.A.S (" + str(settings.withholding_tax_percentage) + "%)",
                    "value": totals["comm_ras"],
                    "currency": "DH",
                    "color": "red",
                    "res_model": "account.move",
                },
                {
                    "type": "comm_net",
                    "label": "odooextra_sales_mdck_commission Net",
                    "value": totals["comm_net"],
                    "currency": "DH",
                    "color": "blue",
                    "res_model": "account.move",
                },
                {
                    "type": "advances",
                    "label": "Acomptes Payés",
                    "value": totals["advances"],
                    "currency": "DH",
                    "color": "red",
                    "res_model": "radiology.cash.operation", 
                },
                {
                    "type": "comm_solde",
                    "label": "À Payer",
                    "value": totals["comm_solde"],
                    "currency": "DH",
                    "color": "success",
                    "res_model": "hr.employee",
                },
            ],
            "rows": rows,
            "totals": totals,
            "payment_history": payment_history,
        }

    def _get_referrer_pivot_data(self, moves, modalities_dict, start_date, end_date):
        """
        Build two pivot datasets:
        1. Referrer x Modality (acts)  — counts + revenue
        2. Referrer x Date buckets     — smart bucketing: daily ≤31d, monthly >31d
        """
        from datetime import date as date_cls

        # ── determine time granularity ────────────────────────────────────────
        delta = 31
        if start_date and end_date:
            if isinstance(start_date, str):
                from datetime import datetime
                start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
                end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
            delta = (end_date - start_date).days

        if delta <= 31:
            def bucket_key(d):
                return d.strftime("%d/%m") if d else "?"
            def bucket_sort_key(d):
                return d.strftime("%Y%m%d") if d else "?"
        else:
            # Monthly buckets
            def bucket_key(d):
                months_fr = ["Jan", "Fév", "Mar", "Avr", "Mai", "Jun",
                             "Jul", "Aoû", "Sep", "Oct", "Nov", "Déc"]
                return f"{months_fr[d.month - 1]} {d.year}" if d else "?"
            def bucket_sort_key(d):
                return d.strftime("%Y%m") if d else "?"

        # ── collect raw data ─────────────────────────────────────────────────
        acts_map = {}     # (referrer_id, modality_key) → {exams, ca}
        time_map = {}     # (referrer_id, bucket_str) → count
        referrers_info = {}  # id → name
        buckets_dict = {}    # sort_key → display_label

        for move in moves:
            ref = move.referring_doctor_id
            if not ref:
                continue
            rid = ref.id
            referrers_info[rid] = ref.name

            invoice_date = move.invoice_date
            bkey = bucket_sort_key(invoice_date)
            blabel = bucket_key(invoice_date)
            buckets_dict[bkey] = blabel

            for line, modality, sign in self._iter_eligible_radiology_lines(move):
                subtotal = (line.price_subtotal or 0.0) * sign

                # Acts pivot
                key = (rid, modality)
                if key not in acts_map:
                    acts_map[key] = {"exams": 0, "ca": 0.0}
                acts_map[key]["exams"] += 1
                acts_map[key]["ca"] += subtotal

                # Time pivot (keyed by sort_key to aggregate correctly)
                tkey = (rid, bkey)
                time_map[tkey] = time_map.get(tkey, 0) + 1

        # ── build acts pivot ─────────────────────────────────────────────────
        modality_cols = sorted(
            {k[1] for k in acts_map},
            key=lambda m: list(modalities_dict.keys()).index(m) if m in modalities_dict else 999
        )
        acts_columns = [
            {"key": m, "label": modalities_dict.get(m, m)} for m in modality_cols
        ]

        acts_rows = []
        for rid, rname in sorted(referrers_info.items(), key=lambda x: x[1]):
            row_total_exams = 0
            row_total_ca = 0.0
            cells = []
            for mod in modality_cols:
                cell = acts_map.get((rid, mod), {"exams": 0, "ca": 0.0})
                cells.append(cell)
                row_total_exams += cell["exams"]
                row_total_ca += cell["ca"]
            acts_rows.append({
                "id": rid,
                "name": rname,
                "cells": cells,
                "total_exams": row_total_exams,
                "total_ca": row_total_ca,
            })

        acts_col_totals = []
        grand_exams = 0
        grand_ca = 0.0
        for mod in modality_cols:
            exams = sum(acts_map.get((rid, mod), {}).get("exams", 0) for rid in referrers_info)
            ca = sum(acts_map.get((rid, mod), {}).get("ca", 0.0) for rid in referrers_info)
            acts_col_totals.append({"exams": exams, "ca": ca})
            grand_exams += exams
            grand_ca += ca

        # ── build time pivot ─────────────────────────────────────────────────
        sorted_bucket_keys = sorted(buckets_dict.keys())
        time_columns = [{"key": bk, "label": buckets_dict[bk]} for bk in sorted_bucket_keys]

        time_rows = []
        for rid, rname in sorted(referrers_info.items(), key=lambda x: x[1]):
            row_total = 0
            cells = []
            for bk in sorted_bucket_keys:
                count = time_map.get((rid, bk), 0)
                cells.append(count)
                row_total += count
            time_rows.append({
                "id": rid,
                "name": rname,
                "cells": cells,
                "total": row_total,
            })

        time_col_totals = [
            sum(time_map.get((rid, bk), 0) for rid in referrers_info)
            for bk in sorted_bucket_keys
        ]

        return {
            "acts": {
                "columns": acts_columns,
                "rows": acts_rows,
                "col_totals": acts_col_totals,
                "grand_exams": grand_exams,
                "grand_ca": grand_ca,
            },
            "time": {
                "columns": time_columns,
                "rows": time_rows,
                "col_totals": time_col_totals,
                "grand_total": sum(time_col_totals),
                "granularity": "monthly" if delta > 31 else "daily",
            },
        }


    @api.model
    def action_open_commission_payment_wizard(self, radiologist_id, amount_total):
        if not radiologist_id:
            return False
        wizard = self.env['radiology.odooextra_sales_mdck_commission.payment.wizard'].create({
            'radiologist_id': radiologist_id,
            'amount_total': amount_total,
            'amount_to_pay': amount_total,
        })
        return {
            'name': _('Règlement de commissions'),
            'type': 'ir.actions.act_window',
            'res_model': 'radiology.odooextra_sales_mdck_commission.payment.wizard',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'res_id': wizard.id,
            'target': 'new',
        }

    def _get_night_shift_data(self, start_date, end_date, personnel_id=None):
        domain = [('date', '>=', start_date), ('date', '<=', end_date), ('state', 'in', ('draft', 'confirmed', 'paid'))]
        if personnel_id:
            domain.append(('personnel_id', '=', int(personnel_id)))
            
        shifts = self.env['radiology.night_shift.operation'].search(domain)
        
        # Aggregate shifts by personnel
        stats_by_personnel = {}
        for shift in shifts:
            pid = shift.personnel_id.id
            name = shift.personnel_id.name
            if pid not in stats_by_personnel:
                stats_by_personnel[pid] = {
                    'id': pid,
                    'name': name,
                    'count': 0,
                    'total_brut': 0.0,
                    'advances': 0.0,
                    'net': 0.0,
                    'details': []
                }
            stats_by_personnel[pid]['count'] += 1
            stats_by_personnel[pid]['total_brut'] += shift.amount
            stats_by_personnel[pid]['details'].append({
                'date': shift.date,
                'type': shift.config_id.display_name,
                'amount': shift.amount
            })

        # Fetch Advances (Acomptes) specifically for night shifts
        op_domain = [
            ('is_night_shift_payment', '=', True),
            ('operation_type', '=', 'withdrawal'),
            ('state', '=', 'confirmed'),
            ('date', '>=', start_date),
            ('date', '<=', end_date)
        ]
        if personnel_id:
            op_domain.append(('radiologist_id', '=', int(personnel_id)))
            
        cash_ops = self.env['radiology.cash.operation'].search(op_domain)
        bank_ops = self.env['radiology.bank.operation'].search(op_domain)
        
        for op in (list(cash_ops) + list(bank_ops)):
            pid = op.radiologist_id.id
            if not pid:
                continue
            if pid in stats_by_personnel:
                stats_by_personnel[pid]['advances'] += op.amount
            else:
                stats_by_personnel[pid] = {
                    'id': pid,
                    'name': op.radiologist_id.name,
                    'count': 0,
                    'total_brut': 0.0,
                    'advances': op.amount,
                    'net': 0.0,
                    'details': []
                }
        
        # Calculate Net
        rows = []
        total_shifts = 0
        total_brut = 0.0
        total_advances = 0.0
        for pid, data in stats_by_personnel.items():
            data['net'] = data['total_brut'] - data['advances']
            rows.append(data)
            total_shifts += data['count']
            total_brut += data['total_brut']
            total_advances += data['advances']
            
        rows.sort(key=lambda x: x['name'])
        
        return {
            'rows': rows,
            'totals': {
                'count': total_shifts,
                'total_brut': total_brut,
                'advances': total_advances,
                'net': total_brut - total_advances
            }
        }

    @api.model
    def action_open_night_shift_payment_wizard(self, personnel_id, amount_total):
        if not personnel_id:
            return False
        wizard = self.env['radiology.odooextra_sales_mdck_commission.payment.wizard'].create({
            'payment_category': 'night_shift',
            'radiologist_id': personnel_id,
            'amount_total': amount_total,
            'amount_to_pay': amount_total,
        })
        return {
            'name': _('Réglement de Gardes'),
            'type': 'ir.actions.act_window',
            'res_model': 'radiology.odooextra_sales_mdck_commission.payment.wizard',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'res_id': wizard.id,
            'target': 'new',
        }

    @api.model
    def action_print_overview_report(self, report_data=None):
        """
        Called from the JS dashboard to generate a QWeb PDF for the overview.
        `report_data` is a dict containing all active filter values:
          period, date_start, date_end, modality_id, patient_sector,
          referring_doctor_id, radiologist_id, granularity
        """
        action = self.env.ref(
            "odooapp_radiology_mdck_analytics.action_report_radiology_overview"
        ).report_action(self.env.company.ids, data=report_data or {})
        
        # Inject dynamic name with date so the downloaded document is named correctly
        today_str = fields.Date.today().strftime("%Y-%m-%d")
        dynamic_name = f"Rapport_Vue_Generale_{today_str}"
        action["name"] = dynamic_name
        action["display_name"] = dynamic_name
        
        return action

    def _get_employee_filter_options(self):
        employee_model = self.env["hr.employee"]
        return {
            "radiologists": employee_model.search_read(
                [("is_radiologue", "=", True)],
                ["id", "name"],
                limit=100,
            ),
            "referrers": employee_model.search_read(
                [("is_referring_doctor", "=", True)],
                ["id", "name"],
                limit=100,
            ),
        }

    @api.model
    def get_dashboard_metadata(self):
        product_template = self.env["product.template"]
        template_fields = product_template.fields_get(["radiology_modality"])
        modality_selection = template_fields.get("radiology_modality", {}).get("selection", [])
        employee_filters = self._get_employee_filter_options()
        modality_configs = self.env["radiology.modality.config"].search([])
        analytics_settings = self.env["radiology.analytics.settings"].get_active_settings()

        return {
            "modalities": [{"id": key, "label": value} for key, value in modality_selection],
            "radiologists": employee_filters["radiologists"],
            "referrers": employee_filters["referrers"],
            "commission_config": {
                "referring_commission_percentage": (
                    analytics_settings.referring_commission_percentage or 0.0
                ),
                "radiologist_by_modality": [
                    {
                        "modality": config.modality,
                        "percentage": config.radiologist_commission_percentage or 0.0,
                    }
                    for config in modality_configs
                    if config.modality
                ],
            },
        }

    @api.model
    def action_print_commissions_report(self, report_data):
        return {
            "type": "ir.actions.report",
            "report_name": "odooapp_radiology_mdck_analytics.report_commissions",
            "report_type": "qweb-pdf",
            "data": report_data,
            "display_name": "Rapport_Commissions",
        }

    @api.model
    def get_dashboard_data(
        self,
        period="today",
        granularity="daily",
        radiologist_id=None,
        referring_doctor_id=None,
        modality_id=None,
        patient_sector=None,
        date_start=None,
        date_end=None,
    ):
        start_date, end_date = self._get_date_range(period, date_start=date_start, date_end=date_end)
        
        # Inject into context for helper logic
        self = self.with_context(
            radiologist_id=radiologist_id,
            start_date=start_date,
            end_date=end_date
        )

        overview_move_domain = self._build_move_domain(
            start_date,
            end_date,
            radiologist_id=radiologist_id,
            referring_doctor_id=referring_doctor_id,
            patient_sector=patient_sector,
            include_refunds=True,
        )
        
        product_template = self.env["product.template"]
        template_fields = product_template.fields_get(["radiology_modality"])
        modality_selection = template_fields.get("radiology_modality", {}).get("selection", [])
        modalities_dict = dict(modality_selection)

        overview_moves = self.env["account.move"].search(overview_move_domain)
        # Apply modality filter if provided (must reassign — returns a new recordset)
        overview_moves = self._filter_moves_by_modality(overview_moves, modality_id)

        radiology_summary = self._build_radiology_summary(
            overview_moves, modalities_dict, modality_id=modality_id
        )
        move_ca = radiology_summary["totals"]["ca"]
        move_paid = radiology_summary["totals"]["paid"]
        
        # Clinical revenue only (Match user request to exclude manual deposits from CA/Payments)
        total_ca = move_ca
        total_collected = move_paid
        
        modality_data = self._get_modality_data(overview_moves, total_ca, modalities_dict, modality_id=modality_id)

        evolution_labels, evolution_data = self._get_radiology_evolution_series(
            overview_moves,
            start_date,
            end_date,
            granularity=granularity,
            modality_id=modality_id,
        )

        overview_data = {
            "kpis": [
                {
                    "type": "ca_total",
                    "label": "CA TOTAL",
                    "value": total_ca,
                    "currency": "DH",
                    "trend": "",
                    "icon": "fa-diamond",
                    "color": "blue",
                    "res_model": "account.move",
                },
                {
                    "type": "payments",
                    "label": "PAIEMENTS",
                    "value": total_collected,
                    "currency": "DH",
                    "trend": "",
                    "suffix": "Radiologie",
                    "icon": "fa-money",
                    "color": "teal",
                    "res_model": "account.move",
                },
                {
                    "type": "pending",
                    "label": "RESTE À RECOUVRER",
                    "value": total_ca - total_collected,
                    "currency": "DH",
                    "trend": "",
                    "suffix": "",
                    "icon": "fa-hourglass-half",
                    "color": "purple",
                    "res_model": "account.move",
                },
            ],
            "ca_evolution_labels": evolution_labels,
            "ca_evolution_data": evolution_data,
            "ca_evolution_granularity": self._normalize_granularity(granularity),
            "modality_data": modality_data[:5],
        }
        
        commissions_data = self._get_commissions_data(
            overview_moves, 
            modalities_dict, 
            modality_id=modality_id,
            start_date=start_date,
            end_date=end_date
        )

        # Performance logic
        prev_start, prev_end = self._get_prev_date_range(period, start_date, end_date)
        prev_moves = self.env["account.move"].search(
            self._build_move_domain(
                prev_start,
                prev_end,
                radiologist_id=radiologist_id,
                referring_doctor_id=referring_doctor_id,
                patient_sector=patient_sector,
                include_refunds=True,
            )
        )
        prev_summary = self._build_radiology_summary(prev_moves, modalities_dict, modality_id=modality_id)
        prev_ca = prev_summary["totals"]["ca"]

        current_bills = self.env["account.move"].search([
            ("invoice_date", ">=", start_date), ("invoice_date", "<=", end_date),
            ("move_type", "=", "in_invoice"), ("state", "=", "posted")
        ])
        cash_expense_model = self.env.get("radiology.cash.expense")
        curr_cash = 0.0
        if cash_expense_model:
            curr_cash = sum(cash_expense_model.search([
                ("date", ">=", start_date), ("date", "<=", end_date), ("state", "=", "confirmed")
            ]).mapped("amount"))

        curr_charges = sum(current_bills.mapped("amount_total_signed")) + curr_cash
        curr_net = total_ca # Simplified for ORM version
        curr_margin = ((curr_net - curr_charges) / curr_net * 100) if curr_net > 0 else 0

        # Aging and liquidity (standard Odoo logic)
        liquidity_journals = self.env["account.journal"].search([("type", "in", ("bank", "cash"))])
        accounts = liquidity_journals.mapped("default_account_id")
        global_safe_balance = 0.0
        if accounts:
            self._cr.execute(
                "SELECT SUM(debit - credit) FROM account_move_line WHERE account_id IN %s AND parent_state = 'posted'",
                [tuple(accounts.ids)],
            )
            global_safe_balance = self._cr.fetchone()[0] or 0.0

        aml_domain = [
            ("account_id", "in", accounts.ids),
            ("date", ">=", start_date),
            ("date", "<=", end_date),
            ("parent_state", "=", "posted"),
            ("payment_id.paired_internal_transfer_payment_id", "=", False),
        ]
        amls = self.env["account.move.line"].search(aml_domain)
        inflow = sum(amls.mapped("debit"))
        outflow = sum(amls.mapped("credit"))

        caisse_data = {
            "balance": global_safe_balance,
            "encaissement": inflow,
            "decaissement": outflow,
            "modality_stats": modality_data[:5],
            "journal": [], # Simplified
        }

        # Night shifts data
        night_shift_data = self._get_night_shift_data(start_date, end_date, personnel_id=radiologist_id)

        # Prescriber pivot tables (referrers x acts / referrers x time)
        referrer_pivot_data = self._get_referrer_pivot_data(
            overview_moves, modalities_dict, start_date, end_date
        )

        employee_filters = self._get_employee_filter_options()
        modalities = [{"id": key, "name": value} for key, value in modality_selection]

        return {
            "overview": overview_data,
            "commissions": commissions_data,
            "referrer_pivot": referrer_pivot_data,
            "performance": {
                "kpis": {
                    "ca": total_ca,
                    "ca_trend": round(((total_ca - prev_ca) / prev_ca * 100), 1) if prev_ca > 0 else 0,
                    "margin": round(curr_margin, 1),
                    "charges": curr_charges,
                    "period_label": self._get_period_label(period),
                },
                "historical": {"labels": [], "ca": [], "charges": [], "marge": []},
                "doctors": [],
                "categories": [],
                "aging": [],
                "total_overdue": 0.0,
            },
            "caisse": caisse_data,
            "night_shifts": night_shift_data,
            "filters": {
                "radiologists": employee_filters["radiologists"],
                "referrers": employee_filters["referrers"],
                "modalities": modalities,
                "patient_sectors": [
                    {"id": "mutualiste", "name": "Mutualiste"},
                    {"id": "prive", "name": "Privé"},
                ],
            },
        }