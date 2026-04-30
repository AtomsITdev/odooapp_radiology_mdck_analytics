/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";

// ────────────────────────────────────────────────────────────────
// Cash ↔ Bank Transfer Dialog
// ────────────────────────────────────────────────────────────────
class CashBankTransferDialog extends Component {
  static template = "odooapp_radiology_mdck_analytics.CashBankTransferDialog";
  static components = { Dialog };
  static props = ["close", "onConfirm", "virement_motifs", "employees"];

  setup() {
    this.state = useState({
      amount: "",
      notes: "",
      date: new Date().toISOString().split('T')[0], // YYYY-MM-DD
      motifId: this.props.virement_motifs && this.props.virement_motifs.length > 0
               ? this.props.virement_motifs[0].id
               : null,
      employeeId: null, // Will be set in onWillStart or similar if needed, but we'll default in template
      loading: false,
      error: "",
      attachmentName: "",
      attachmentData: "",   // base64 string (no prefix)
    });
  }

  onFileChange(ev) {
    const file = ev.target.files[0];
    if (!file) {
      this.state.attachmentName = "";
      this.state.attachmentData = "";
      return;
    }
    this.state.attachmentName = file.name;
    const reader = new FileReader();
    reader.onload = (e) => {
      const result = e.target.result;
      if (result) {
        // Strip the data:...;base64, prefix
        this.state.attachmentData = result.split(",")[1] || "";
      }
    };
    reader.readAsDataURL(file);
  }

  get parsedAmount() {
    return parseFloat(this.state.amount) || 0;
  }

  async confirm() {
    this.state.error = "";
    const amount = parseFloat(this.state.amount);
    if (!amount || amount <= 0) {
      this.state.error = "Veuillez saisir un montant valide (> 0).";
      return;
    }
    this.state.loading = true;
    try {
      await this.props.onConfirm(
        amount,
        "cash_to_bank",
        this.state.notes,
        this.state.attachmentName,
        this.state.attachmentData,
        this.state.motifId,
        this.state.date,
        this.state.employeeId,
      );
      this.props.close();
    } catch (e) {
      this.state.error = e.message || "Une erreur est survenue.";
    } finally {
      this.state.loading = false;
    }
  }
}

export class RadiologyCaisseDashboard extends Component {
  static components = { CashBankTransferDialog };
  setup() {
    this.action = useService("action");
    this.orm = useService("orm");
    this.dialog = useService("dialog");

    // Helper to format date as YYYY-MM-DD in local time
    const formatDate = (date) => {
      const y = date.getFullYear();
      const m = String(date.getMonth() + 1).padStart(2, "0");
      const d = String(date.getDate()).padStart(2, "0");
      return `${y}-${m}-${d}`;
    };

    const today = formatDate(new Date());

    this.state = useState({
      active_tab: "cash", // 'cash' or 'bank'
      today_formatted: new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "long",
      }).format(new Date()),
      data: {
        total_balance: 0,
        all_components: {
          balance: 0,
          total_depots: 0,
          total_retraits: 0,
        },
        daily_summary: {
          ops_count: 0,
          total_deposits: 0,
          nb_deposits: 0,
          total_withdrawals: 0,
          nb_withdrawals: 0,
        },
        operations: [],
      },
      filters: {
        period: "today", // 'today', 'yesterday', 'this_week', 'this_month', 'all', 'custom'
        date_from: today,
        date_to: today,
        type: "",
        origin: "",
        show_all: false,
      },
    });

    onWillStart(async () => {
      await this.loadData();
    });
  }

  async loadData() {
    const data = await this.orm.call(
      "radiology.caisse.dashboard",
      "get_dashboard_data",
      [],
      {
        journal_type: this.state.active_tab,
        filter_date: this.state.filters.date_from || null,
        filter_date_to: this.state.filters.date_to || null,
        filter_type: this.state.filters.type || null,
        filter_origin: this.state.filters.origin || null,
        show_all: this.state.filters.show_all || this.state.filters.period === "all",
      },
    );
    Object.assign(this.state.data, data);
  }

  async toggleAllHistory() {
    this.state.filters.show_all = !this.state.filters.show_all;
    if (this.state.filters.show_all) {
        this.state.filters.period = "all";
        this.state.filters.date_from = "";
        this.state.filters.date_to = "";
    } else {
        await this.setPeriodFilter("today");
        return; // setPeriodFilter calls loadData
    }
    await this.loadData();
  }

  async setPeriodFilter(period) {
    this.state.filters.period = period;

    // Helper to format date as YYYY-MM-DD in local time
    const formatDate = (date) => {
        const y = date.getFullYear();
        const m = String(date.getMonth() + 1).padStart(2, '0');
        const d = String(date.getDate()).padStart(2, '0');
        return `${y}-${m}-${d}`;
    };

    const now = new Date();
    let from = "";
    let to = "";

    switch (period) {
      case "today":
        from = to = formatDate(now);
        break;
      case "yesterday":
        const yesterday = new Date();
        yesterday.setDate(now.getDate() - 1);
        from = to = formatDate(yesterday);
        break;
      case "this_week":
        const day = now.getDay(); // 0 (Sun) to 6 (Sat)
        const diff = now.getDate() - day + (day === 0 ? -6 : 1); // adjust when day is sunday
        const startOfWeek = new Date(now.setDate(diff));
        const endOfWeek = new Date(startOfWeek);
        endOfWeek.setDate(startOfWeek.getDate() + 6);
        from = formatDate(startOfWeek);
        to = formatDate(endOfWeek);
        break;
      case "this_month":
        const startOfMonth = new Date(now.getFullYear(), now.getMonth(), 1);
        const endOfMonth = new Date(now.getFullYear(), now.getMonth() + 1, 0);
        from = formatDate(startOfMonth);
        to = formatDate(endOfMonth);
        break;
      case "all":
        from = to = "";
        break;
      case "custom":
        return;
    }

    this.state.filters.date_from = from;
    this.state.filters.date_to = to;
    await this.loadData();
  }

  async switchTab(tab) {
    this.state.active_tab = tab;
    // Reset type filter when switching tabs
    this.state.filters.type = "";
    await this.loadData();
  }

  async setTypeFilter(type) {
    this.state.filters.type = type;
    await this.loadData();
  }

  async setOriginFilter(origin) {
    this.state.filters.origin = origin;
    await this.loadData();
  }

  async resetFilters() {
    this.state.filters = {
      period: "today",
      date_from: (() => {
          const now = new Date();
          const y = now.getFullYear();
          const m = String(now.getMonth() + 1).padStart(2, '0');
          const d = String(now.getDate()).padStart(2, '0');
          return `${y}-${m}-${d}`;
      })(),
      date_to: (() => {
          const now = new Date();
          const y = now.getFullYear();
          const m = String(now.getMonth() + 1).padStart(2, '0');
          const d = String(now.getDate()).padStart(2, '0');
          return `${y}-${m}-${d}`;
      })(),
      type: "",
      origin: "",
    };
    await this.loadData();
  }

  async openTransferDialog() {
    this.dialog.add(CashBankTransferDialog, {
      virement_motifs: this.state.data.virement_motifs || [],
      employees: this.state.data.employees || [],
      onConfirm: async (amount, direction, notes, attachmentName, attachmentData, motifId, date, employeeId) => {
        await this.orm.call(
          "radiology.caisse.dashboard",
          "do_cash_bank_transfer",
          [],
          {
            amount,
            direction,
            notes,
            attachment_name: attachmentName || null,
            attachment_data: attachmentData || null,
            cash_motif_id: motifId,
            date,
            employee_id: employeeId || null
          },
        );
        await this.loadData();
      },
    });
  }

  async openConfig() {

    const model =
      this.state.active_tab === "cash"
        ? "radiology.cash.motif"
        : "radiology.bank.motif";
    const title =
      this.state.active_tab === "cash"
        ? "Configuration des Motifs (Caisse)"
        : "Configuration des Motifs (Banque)";

    await this.action.doAction({
      type: "ir.actions.act_window",
      name: title,
      res_model: model,
      views: [
        [false, "list"],
        [false, "form"],
      ],
      target: "new",
    });
  }

  // Keep old name for backward compat (still used by sidebar "Caisse" which renders this component)
  async openMotifConfig() {
    return this.openConfig();
  }

  async createNewOperation() {
    const model =
      this.state.active_tab === "cash"
        ? "radiology.cash.operation"
        : "radiology.bank.operation";
    const title =
      this.state.active_tab === "cash"
        ? "Nouvelle opération de caisse"
        : "Nouvelle opération de banque";

    await this.action.doAction(
      {
        type: "ir.actions.act_window",
        name: title,
        res_model: model,
        views: [[false, "form"]],
        target: "new",
      },
      {
        onClose: () => this.loadData(),
      },
    );
  }

  async editOperation(op) {
    let resModel = "";
    let resId = parseInt(op.id.split("_")[1]);

    if (op.origin === "Manuel") {
      resModel =
        this.state.active_tab === "cash"
          ? "radiology.cash.operation"
          : "radiology.bank.operation";
    } else if (op.origin === "Dépense") {
      resModel = "radiology.cash.expense";
    } else if (op.origin === "Facture") {
      resModel = "account.payment";
    }

    if (resModel) {
      await this.action.doAction(
        {
          type: "ir.actions.act_window",
          name: "Modifier opération",
          res_model: resModel,
          res_id: resId,
          views: [[false, "form"]],
          target: "new",
        },
        {
          onClose: () => this.loadData(),
        },
      );
    }
  }
  
  async navigateToOrigin(op) {
    if (op.origin === "Facture" && op.invoice_id) {
        // Navigate to the linked invoice
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: "Facture",
            res_model: "account.move",
            res_id: op.invoice_id,
            views: [[false, "form"]],
            target: "current",
        });
    } else {
        // For other types, use the standard edit form
        await this.editOperation(op);
    }
  }

  async deleteOperation(op) {
    this.dialog.add(ConfirmationDialog, {
      body: `Êtes-vous sûr de vouloir supprimer cette opération (${op.amount} DH - ${op.motif_name}) ?`,
      confirm: async () => {
        let resModel = "";
        let resId = parseInt(op.id.split("_")[1]);

        if (op.origin === "Manuel") {
          resModel =
            this.state.active_tab === "cash"
              ? "radiology.cash.operation"
              : "radiology.bank.operation";
        } else if (op.origin === "Dépense") {
          resModel = "radiology.cash.expense";
        } else if (op.origin === "Facture") {
          resModel = "account.payment";
        }

        if (resModel) {
          await this.orm.unlink(resModel, [resId]);
          await this.loadData();
        }
      },
      cancel: () => {},
    });
  }

  formatCurrency(value) {
    if (!value) return "0";
    return new Intl.NumberFormat("fr-MA").format(value);
  }
}

RadiologyCaisseDashboard.template =
  "odooapp_radiology_mdck_analytics.CaisseDashboard";

registry
  .category("actions")
  .add(
    "odooapp_radiology_mdck_analytics.caisse_dashboard",
    RadiologyCaisseDashboard,
  );
