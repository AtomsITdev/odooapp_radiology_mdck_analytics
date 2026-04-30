from odoo import api, fields, models


class RadiologyCaisseDashboard(models.AbstractModel):
    _name = "radiology.caisse.dashboard"
    _description = "Caisse Dashboard API"

    def _build_date_domain(self, filter_date=None, filter_date_to=None, show_all=False):
        if show_all:
            return []
        if filter_date and filter_date_to:
            return [("date", ">=", filter_date), ("date", "<=", filter_date_to)]
        if filter_date:
            return [("date", "=", filter_date)]
        return [("date", "=", fields.Date.context_today(self))]

    def _get_manual_operations(self, filter_date=None, filter_date_to=None, show_all=False):
        domain = [("state", "=", "confirmed")]
        domain.extend(self._build_date_domain(filter_date, filter_date_to, show_all=show_all))
        return self.env["radiology.cash.operation"].search(domain)

    def _get_cash_expenses(self, filter_date=None, filter_date_to=None, show_all=False):
        domain = [("state", "=", "confirmed")]
        domain.extend(self._build_date_domain(filter_date, filter_date_to, show_all=show_all))
        return self.env["radiology.cash.expense"].search(domain)

    def _get_payments(self, filter_date=None, filter_date_to=None, show_all=False, journal_types=None):
        if journal_types is None:
            journal_types = ['cash'] # Default to cash for backward compatibility

        domain = [
            ("state", "not in", ("draft", "canceled", "rejected")),
            ("journal_id.type", "in", journal_types),
        ]
        domain.extend(self._build_date_domain(filter_date, filter_date_to, show_all=show_all))
        return self.env["account.payment"].search(domain)

    def _get_total_balance(self, journal_types=None):
        if journal_types is None:
            journal_types = ['cash']  # Default to cash for backward compatibility

        settings = self.env["radiology.analytics.settings"].get_active_settings()
        bank_fee_rate = (settings.bank_commission_percentage or 0.0) / 100.0

        # Get accounting balance for specified journal types
        # For bank journals, we subtract the odooextra_sales_mdck_commission from DEPOSITS
        self._cr.execute(
            """
            SELECT journal_id, SUM(amount_company_currency_signed)
            FROM account_payment
            WHERE state NOT IN ('draft', 'canceled', 'rejected')
                AND journal_id IN (
                    SELECT id FROM account_journal WHERE type IN %s
                )
            GROUP BY journal_id
            """,
            [tuple(journal_types)],
        )
        
        journal_results = self._cr.fetchall()
        accounting_balance = 0.0
        
        for journal_id, amount in journal_results:
            journal = self.env['account.journal'].browse(journal_id)
            if journal.type == 'bank' and amount > 0:
                # Deduct fees from positive balance (deposits)
                # Note: This is a simplified approach. In a more complex setup, 
                # we would iterate over each deposit line.
                accounting_balance += amount * (1.0 - bank_fee_rate)
            else:
                accounting_balance += amount

        manual_balance = 0.0
        expense_balance = 0.0

        if 'cash' in journal_types:
            manual_operations = self.env["radiology.cash.operation"].search([("state", "=", "confirmed")])
            manual_balance = sum(
                operation.amount if operation.operation_type == "deposit" else -operation.amount
                for operation in manual_operations
            )

            expenses = self.env["radiology.cash.expense"].search([("state", "=", "confirmed")])
            expense_balance = sum(expense.amount for expense in expenses)

        if 'bank' in journal_types:
            bank_operations = self.env["radiology.bank.operation"].search([("state", "=", "confirmed")])
            manual_balance += sum(
                op.amount if op.operation_type == "deposit" else -op.amount
                for op in bank_operations
            )

        return accounting_balance + manual_balance - expense_balance

    def _build_combined_flow(self, filter_date=None, filter_date_to=None, show_all=False, journal_types=None):
        if journal_types is None:
            journal_types = ['cash'] # Default to cash for backward compatibility

        settings = self.env["radiology.analytics.settings"].get_active_settings()
        bank_fee_rate = (settings.bank_commission_percentage or 0.0) / 100.0
        
        flow = []

        if 'cash' in journal_types:
            for operation in self._get_manual_operations(
                filter_date=filter_date,
                filter_date_to=filter_date_to,
                show_all=show_all,
            ):
                flow.append(
                    {
                        "id": f"manual_{operation.id}",
                        "amount": operation.amount,
                        "operation_type": operation.operation_type,
                        "date": operation.date.strftime("%Y-%m-%d"),
                        "origin": "Manuel",
                        "employee_name": operation.employee_id.name if operation.employee_id else "",
                        "motif_name": operation.motif_id.name if operation.motif_id else "",
                        "is_virement": operation.is_virement,
                        "notes": operation.notes or "",
                        "icon": "fa-hand-paper-o",
                        "has_attachments": bool(operation.attachment_ids),
                        "payment_date": operation.date.strftime("%Y-%m-%d"),
                        "invoice_date": operation.date.strftime("%Y-%m-%d"),
                        "invoice_id": None,
                    }
                )

            for expense in self._get_cash_expenses(
                filter_date=filter_date,
                filter_date_to=filter_date_to,
                show_all=show_all,
            ):
                flow.append(
                    {
                        "id": f"expense_{expense.id}",
                        "amount": expense.amount,
                        "operation_type": "withdrawal",
                        "date": expense.date.strftime("%Y-%m-%d"),
                        "origin": "Dépense",
                        "employee_name": expense.responsible_id.name if expense.responsible_id else "",
                        "motif_name": dict(expense._fields["type"].selection).get(expense.type) or "",
                        "notes": expense.description or "",
                        "icon": "fa-shopping-cart",
                        "has_attachments": bool(expense.attachment_ids),
                        "payment_date": expense.date.strftime("%Y-%m-%d"),
                        "invoice_date": expense.date.strftime("%Y-%m-%d"),
                        "invoice_id": None,
                    }
                )

        # Bank manual operations (radiology.bank.operation)
        if 'bank' in journal_types:
            bank_domain = [("state", "=", "confirmed")]
            bank_domain.extend(self._build_date_domain(filter_date, filter_date_to, show_all=show_all))
            for op in self.env["radiology.bank.operation"].search(bank_domain):
                # Self-healing for historic records: if it's not marked but motif says Virement, fix it.
                is_virement = op.is_virement
                if not is_virement and op.motif_id and "Virement" in op.motif_id.name:
                    is_virement = True
                    op.sudo().write({'is_virement': True})

                flow.append(
                    {
                        "id": f"bank_{op.id}",
                        "amount": op.amount or 0.0,
                        "operation_type": op.operation_type,
                        "date": op.date.strftime("%Y-%m-%d"),
                        "origin": "Manuel",
                        "employee_name": op.employee_id.name if op.employee_id else "",
                        "motif_name": op.motif_id.name if op.motif_id else "",
                        "is_virement": is_virement,
                        "notes": op.notes or "",
                        "icon": "fa-university",
                        "has_attachments": bool(op.attachment_ids),
                        "payment_date": op.date.strftime("%Y-%m-%d"),
                        "invoice_date": op.date.strftime("%Y-%m-%d"),
                        "invoice_id": None,
                    }
                )

        for payment in self._get_payments(
            filter_date=filter_date,
            filter_date_to=filter_date_to,
            show_all=show_all,
            journal_types=journal_types,
        ):
            motif = payment.name
            if "reconciled_invoice_ids" in payment._fields and payment.reconciled_invoice_ids:
                motif = payment.reconciled_invoice_ids[0].name
            elif "reconciled_bill_ids" in payment._fields and payment.reconciled_bill_ids:
                motif = payment.reconciled_bill_ids[0].name

            real_amount = getattr(payment, 'amount_company_currency_signed', 0.0)
            is_bank = payment.journal_id.type == 'bank'
            op_type = "deposit" if real_amount > 0 else "withdrawal"
            amount_val = abs(real_amount)
            
            fee_amount = 0.0
            net_amount = amount_val
            
            if is_bank and op_type == "deposit":
                fee_amount = amount_val * bank_fee_rate
                net_amount = amount_val - fee_amount

            invoice_date = ""
            invoice_id = None
            if "reconciled_invoice_ids" in payment._fields and payment.reconciled_invoice_ids:
                invoice = payment.reconciled_invoice_ids[0]
                invoice_date = invoice.invoice_date.strftime("%Y-%m-%d") if invoice.invoice_date else ""
                invoice_id = invoice.id
            elif "reconciled_bill_ids" in payment._fields and payment.reconciled_bill_ids:
                invoice = payment.reconciled_bill_ids[0]
                invoice_date = invoice.invoice_date.strftime("%Y-%m-%d") if invoice.invoice_date else ""
                invoice_id = invoice.id

            flow.append(
                {
                    "id": f"payment_{payment.id}",
                    "amount": amount_val,
                    "bank_fee": fee_amount,
                    "net_amount": net_amount,
                    "operation_type": op_type,
                    "date": payment.date.strftime("%Y-%m-%d"),
                    "origin": "Facture",
                    "employee_name": payment.create_uid.name if payment.create_uid else "",
                    "motif_name": motif or "",
                    "notes": payment.move_id.ref if "move_id" in payment._fields and payment.move_id else (getattr(payment, "ref", "") or ""),
                    "icon": "fa-file-text-o",
                    "has_attachments": False,
                    "payment_date": payment.date.strftime("%Y-%m-%d"),
                    "invoice_date": invoice_date,
                    "invoice_id": invoice_id,
                }
            )

        flow.sort(key=lambda item: (item["date"], str(item["id"])), reverse=True)
        return flow

    @api.model
    def get_dashboard_data(
        self,
        filter_date=None,
        filter_date_to=None,
        filter_type=None,
        show_all=False,
        journal_type=None,   # v2 API: single string ('cash' | 'bank')
        journal_types=None,  # list API: ['cash'] | ['bank']
        filter_origin=None,
    ):
        # Normalise: journal_type (string) takes precedence over journal_types (list)
        if journal_type is not None:
            journal_types = [journal_type]
        if journal_types is None:
            journal_types = ['cash']  # Default to cash if nothing specified

        operations = self._build_combined_flow(
            filter_date=filter_date,
            filter_date_to=filter_date_to,
            show_all=show_all,
            journal_types=journal_types,
        )
        settings = self.env["radiology.analytics.settings"].get_active_settings()
        
        if filter_origin:
            operations = [
                operation
                for operation in operations
                if operation.get("origin") == filter_origin
            ]

        if filter_type:
            operations = [
                operation
                for operation in operations
                if operation["operation_type"] == filter_type
            ]

        # Include ALL operations in summaries (virements included).
        # We only exclude them from Global Turnover in radiostat_dashboard.py
        
        total_deposits = sum(
            operation.get("net_amount", operation["amount"])
            for operation in operations
            if operation["operation_type"] == "deposit"
        )
        total_withdrawals = sum(
            operation["amount"]
            for operation in operations
            if operation["operation_type"] == "withdrawal"
        )
        nb_deposits = len(
            [operation for operation in operations if operation["operation_type"] == "deposit"]
        )
        nb_withdrawals = len(
            [
                operation
                for operation in operations
                if operation["operation_type"] == "withdrawal"
            ]
        )
        total_balance = self._get_total_balance(journal_types=journal_types)

        return {
            "total_balance": total_balance,
            "bank_commission_rate": settings.bank_commission_percentage if 'bank' in journal_types else 0,
            "all_components": {
                "balance": total_balance,
                "total_depots": total_deposits,
                "total_retraits": -total_withdrawals,
            },
            "daily_summary": {
                "ops_count": len(operations),
                "total_deposits": total_deposits,
                "nb_deposits": nb_deposits,
                "total_withdrawals": total_withdrawals,
                "nb_withdrawals": nb_withdrawals,
            },
            "operations": operations,
            "virement_motifs": [
                {"id": m.id, "name": m.name}
                for m in self.env["radiology.cash.motif"].search([("is_virement_motif", "=", True)])
            ],
            "employees": [
                {"id": u.id, "name": u.name}
                for u in self.env["res.users"].search([("share", "=", False)])
            ],
        }

    @api.model
    def get_caisse_data(
        self,
        filter_date=None,
        filter_date_to=None,
        filter_type=None,
        show_all=False,
    ):
        """
        Backward-compatible alias for get_dashboard_data, specifically for 'cash' journal type.
        """
        return self.get_dashboard_data(
            filter_date=filter_date,
            filter_date_to=filter_date_to,
            filter_type=filter_type,
            show_all=show_all,
            journal_types=['cash'], # Force 'cash' for backward compatibility
        )

    @api.model
    def do_cash_bank_transfer(self, amount, direction='cash_to_bank', notes='',
                              attachment_name=None, attachment_data=None, cash_motif_id=None, date=None, employee_id=None):
        """
        Atomic cash → bank transfer.
        Creates a cash withdrawal + bank deposit in one transaction.
        Optionally attaches a justificative to both operations.
        """
        if not amount or amount <= 0:
            raise Exception("Le montant doit être strictement positif.")

        # Use provided date or fallback to today
        transfer_date = fields.Date.from_string(date) if date else fields.Date.context_today(self)
        employee_to_use = self.env['res.users'].browse(employee_id) if employee_id else self.env.user

        def _get_or_create_motif(model, name, op_type, is_virement=False):
            # Prefer using a motif marked as virement first if applicable
            if model == "radiology.cash.motif" and is_virement:
                motif = self.env[model].search([("is_virement_motif", "=", True)], limit=1)
                if motif:
                    return motif

            motif = self.env[model].search([("name", "=", name)], limit=1)
            if not motif:
                vals = {"name": name, "operation_type": op_type}
                if model == "radiology.cash.motif" and is_virement:
                    vals["is_virement_motif"] = True
                motif = self.env[model].create(vals)
            return motif

        created_ops = []
        if direction == 'cash_to_bank':
            if cash_motif_id:
                cash_motif = self.env["radiology.cash.motif"].browse(cash_motif_id)
            else:
                cash_motif = _get_or_create_motif("radiology.cash.motif", "Virement vers Banque", "withdrawal", is_virement=True)
            
            bank_motif = _get_or_create_motif("radiology.bank.motif", "Virement depuis Caisse", "deposit")

            cash_op = self.env["radiology.cash.operation"].create({
                "operation_type": "withdrawal",
                "amount": amount,
                "date": transfer_date,
                "motif_id": cash_motif.id,
                "notes": notes or "Virement automatique vers Banque",
                "employee_id": employee_to_use.id,
            })
            bank_op = self.env["radiology.bank.operation"].create({
                "operation_type": "deposit",
                "amount": amount,
                "date": transfer_date,
                "motif_id": bank_motif.id,
                "notes": notes or "Virement automatique depuis Caisse",
                "employee_id": employee_to_use.id,
                "is_virement": True,
            })
            created_ops = [
                ("radiology.cash.operation", cash_op.id),
                ("radiology.bank.operation", bank_op.id),
            ]

        else:
            raise Exception(f"Direction inconnue: {direction}")

        # Attach the uploaded file to both created operations
        if attachment_name and attachment_data:
            for res_model, res_id in created_ops:
                attachment = self.env["ir.attachment"].create({
                    "name": attachment_name,
                    "datas": attachment_data,   # base64 string from the frontend
                    "res_model": res_model,
                    "res_id": res_id,
                })
                # Link to the Many2many field so it appears in Odoo views
                self.env[res_model].browse(res_id).write({
                    'attachment_ids': [(4, attachment.id)]
                })

        return True

