/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Layout } from "@web/search/layout";
import { Component, onWillStart, useState, useEffect, useRef } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { loadBundle } from "@web/core/assets";
import { RadiologyCaisseDashboard } from "./caisse_dashboard";

export class RadiologyAnalyticsDashboard extends Component {
  static template = "odooapp_radiology_mdck_analytics.Dashboard";
  static components = { Layout, RadiologyCaisseDashboard };

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.periods = {
      today: "Aujourd'hui",
      yesterday: "Hier",
      this_week: "Cette semaine",
      this_month: "Ce mois",
      last_month: "Mois dernier",
      "3_months": "3 derniers mois",
      year: "Cette année",
      last_year: "Année dernière",
      custom: "Personnalisée",
    };

    this.state = useState({
      data: {},
      activeView: "overview", // overview, commissions, caisse, gardes, referrers
      period: "today",
      radiologist_id: null,
      referring_doctor_id: null,
      modality_id: null,
      patient_sector: null,
      granularity: "daily",
      date_start: null,
      date_end: null,
      filterOptions: {
        radiologists: [],
        referrers: [],
        modalities: [],
        patient_sectors: [],
      },
      showCommissionDetails: false,
      showGardeDetails: false,
      pivotMode: "acts", // acts | time
      pivotMetric: "exams", // exams | ca
    });

    this.charts = {};
    this.chartRefs = {
      caEvolution: useRef("caEvolution"),
      modalityChart: useRef("modalityChart"),
      caChargesChart: useRef("caChargesChart"),
      marginChart: useRef("marginChart"),
    };
    this.sidebarRef = useRef("sidebar");
    this.sidebarOverlayRef = useRef("sidebarOverlay");

    onWillStart(async () => {
      await loadBundle("web.chartjs_lib");
      await this._fetchData();
    });

    useEffect(
      () => {
        this._renderCharts();
        return () => this._destroyCharts();
      },
      () => [this.state.activeView, this.state.data],
    );
  }

  async _fetchData() {
    const result = await this.orm.call(
      "radiology.analytics.dashboard",
      "get_dashboard_data",
      [],
      {
        period: this.state.period,
        granularity: this.state.granularity,
        radiologist_id: this.state.radiologist_id,
        referring_doctor_id: this.state.referring_doctor_id,
        modality_id: this.state.modality_id,
        patient_sector: this.state.patient_sector,
        date_start: this.state.date_start,
        date_end: this.state.date_end,
        context: this.props.context,
      },
    );
    this.state.data = result;
    if (result.filters) {
      this.state.filterOptions = result.filters;
    }
  }

  async printOverview() {
    await this.action.doAction({
      type: "ir.actions.report",
      report_name: "odooapp_radiology_mdck_analytics.report_overview",
      report_type: "qweb-pdf",
      data: {
        period: this.state.period,
        date_start: this.state.date_start,
        date_end: this.state.date_end,
        modality_id: this.state.modality_id,
        patient_sector: this.state.patient_sector,
        referring_doctor_id: this.state.referring_doctor_id,
        radiologist_id: this.state.radiologist_id,
        granularity: this.state.granularity,
      },
      display_name: `Rapport_Performance_${this.state.period}_${this.state.date_start || new Date().toISOString().split('T')[0]}`,
    });
  }

  changeView(view) {
    this.state.activeView = view;
    // Close sidebar on mobile after navigating
    this.closeSidebar();
  }

  async onKpiClick(kpi) {
    if (!kpi.res_model) return;

    if (kpi.has_manual) {
      this.env.services.dialog.add(ConfirmationDialog, {
        body: "Ce KPI contient des données mixtes. Souhaitez-vous voir les données Odoo ou les opérations de caisse manuelles ?",
        confirmLabel: "Données Odoo",
        cancelLabel: "Opérations Caisse",
        confirm: () => this._doDrillDown(kpi, kpi.res_model),
        cancel: () => this._doDrillDown(kpi, "radiology.cash.operation"),
      });
    } else {
      this._doDrillDown(kpi, kpi.res_model);
    }
  }

  async _doDrillDown(kpi, model) {
    const domain = this._buildDrillDownDomain(kpi, model);
    await this.action.doAction({
      type: "ir.actions.act_window",
      name: kpi.label,
      res_model: model,
      domain: domain,
      views: [
        [false, "list"],
        [false, "form"],
      ],
      target: "current",
    });
  }

  _buildDrillDownDomain(kpi, targetModel) {
    const {
      period,
      date_start,
      date_end,
      radiologist_id,
      referring_doctor_id,
      modality_id,
      patient_sector,
    } = this.state;
    let domain = [];
    const model = targetModel || kpi.res_model;
    let dateField = model === "account.move" ? "invoice_date" : "date";

    // 1. Handle Dates
    if (period === "custom" && date_start && date_end) {
      domain.push([dateField, ">=", date_start], [dateField, "<=", date_end]);
    } else if (period !== "all") {
      const now = new Date();
      const formatDate = (date) => {
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, "0");
        const day = String(date.getDate()).padStart(2, "0");
        return `${year}-${month}-${day}`;
      };

      if (period === "today") {
        domain.push([dateField, "=", formatDate(now)]);
      } else if (period === "yesterday") {
        const yesterday = new Date(now);
        yesterday.setDate(now.getDate() - 1);
        domain.push([dateField, "=", formatDate(yesterday)]);
      } else if (period === "this_week") {
        const daysToMonday = now.getDay() === 0 ? -6 : 1 - now.getDay();
        const start = new Date(now);
        start.setDate(now.getDate() + daysToMonday);
        const end = new Date(start);
        end.setDate(start.getDate() + 6);
        domain.push(
          [dateField, ">=", formatDate(start)],
          [dateField, "<=", formatDate(end)],
        );
      } else if (period === "this_month") {
        const start = new Date(now.getFullYear(), now.getMonth(), 1);
        // End = today (month may still be ongoing)
        domain.push(
          [dateField, ">=", formatDate(start)],
          [dateField, "<=", formatDate(now)],
        );
      } else if (period === "last_month") {
        const start = new Date(now.getFullYear(), now.getMonth() - 1, 1);
        const end = new Date(now.getFullYear(), now.getMonth(), 0);
        domain.push(
          [dateField, ">=", formatDate(start)],
          [dateField, "<=", formatDate(end)],
        );
      } else if (period === "3_months") {
        const start = new Date(now.getFullYear(), now.getMonth() - 2, 1);
        domain.push(
          [dateField, ">=", formatDate(start)],
          [dateField, "<=", formatDate(now)],
        );
      } else if (period === "year") {
        const start = new Date(now.getFullYear(), 0, 1);
        // End = today (year may still be ongoing)
        domain.push(
          [dateField, ">=", formatDate(start)],
          [dateField, "<=", formatDate(now)],
        );
      } else if (period === "last_year") {
        const prevYear = now.getFullYear() - 1;
        domain.push(
          [dateField, ">=", `${prevYear}-01-01`],
          [dateField, "<=", `${prevYear}-12-31`],
        );
      }
    }

    // 2. Specific KPI & Model Logic
    if (model === "account.move") {
      domain.push(["move_type", "=", "out_invoice"], ["state", "=", "posted"]);
      if (radiologist_id) domain.push(["radiologist_id", "=", radiologist_id]);
      if (referring_doctor_id)
        domain.push(["referring_doctor_id", "=", referring_doctor_id]);
      if (patient_sector) domain.push(["patient_sector", "=", patient_sector]);
      if (kpi.type === "pending") {
        domain.push(["payment_state", "not in", ["paid", "in_payment"]]);
      } else if (kpi.type === "paid") {
        domain.push(["payment_state", "in", ["paid", "in_payment"]]);
      }
    } else if (model === "account.payment") {
      domain.push(["state", "not in", ["draft", "canceled", "rejected"]]);
      domain.push(["partner_type", "=", "customer"]);
    } else if (model === "radiology.cash.operation") {
      domain.push(["state", "=", "confirmed"]);
      domain.push(["operation_type", "=", "deposit"]);
      domain.push(["is_virement", "=", false]);
    }

    return domain;
  }

  toggleSidebar() {
    const sidebar = this.sidebarRef.el;
    const overlay = this.sidebarOverlayRef.el;
    if (!sidebar) return;
    const isOpen = sidebar.classList.contains("sidebar-open");
    if (isOpen) {
      sidebar.classList.remove("sidebar-open");
      if (overlay) overlay.classList.remove("active");
    } else {
      sidebar.classList.add("sidebar-open");
      if (overlay) overlay.classList.add("active");
    }
  }

  closeSidebar() {
    const sidebar = this.sidebarRef.el;
    const overlay = this.sidebarOverlayRef.el;
    if (sidebar) sidebar.classList.remove("sidebar-open");
    if (overlay) overlay.classList.remove("active");
  }

  toggleCommissionDetails() {
    this.state.showCommissionDetails = !this.state.showCommissionDetails;
  }

  async onPayCommissions() {
    if (!this.state.radiologist_id) return;

    const action = await this.orm.call(
      "radiology.analytics.dashboard",
      "action_open_commission_payment_wizard",
      [],
      {
        radiologist_id: this.state.radiologist_id,
        amount_total: this.state.data.commissions.totals.comm_solde,
      },
    );

    if (action) {
      this.action.doAction(action);
    }
  }

  async onPayGardes(personnelId, amount) {
    const pid = personnelId || this.state.radiologist_id;
    const amt = amount || (this.state.data.night_shifts ? this.state.data.night_shifts.totals.net : 0);
    if (!pid) return;

    const action = await this.orm.call(
      "radiology.analytics.dashboard",
      "action_open_night_shift_payment_wizard",
      [],
      {
        personnel_id: pid,
        amount_total: amt,
      },
    );
    if (action) {
      this.action.doAction(action);
    }
  }

  toggleGardeDetails() {
    this.state.showGardeDetails = !this.state.showGardeDetails;
  }

  async onAddGarde() {
    await this.action.doAction({
      type: "ir.actions.act_window",
      name: "Ajouter une Garde",
      res_model: "radiology.night_shift.operation",
      views: [[false, "form"]],
      target: "new",
      context: {
        default_date: new Date().toISOString().split("T")[0],
      },
    }, {
      onClose: () => this._fetchData(),
    });
  }

  async onViewHistory(type) {
    const model =
      type === "cash" ? "radiology.cash.operation" : "radiology.bank.operation";
    const actionId =
      type === "cash"
        ? "odooapp_radiology_mdck_analytics.action_radiology_cash_commission_payment"
        : "odooapp_radiology_mdck_analytics.action_radiology_bank_commission_payment";

    await this.action.doAction(actionId, {
      additionalContext: {
        search_default_radiologist_id: this.state.radiologist_id,
      },
    });
  }

  async changePeriod(period) {
    this.state.period = period;
    if (period !== "custom") {
      this.state.date_start = null;
      this.state.date_end = null;
    }
    await this._fetchData();
  }

  async changeRadiologist(doctorId) {
    this.state.radiologist_id = doctorId || null;
    await this._fetchData();
  }

  async changeReferrer(doctorId) {
    this.state.referring_doctor_id = doctorId || null;
    await this._fetchData();
  }

  async changeModality(modalityId) {
    this.state.modality_id = modalityId || null;
    await this._fetchData();
  }

  async changePatientSector(sector) {
    this.state.patient_sector = sector || null;
    await this._fetchData();
  }

  async changeGranularity(granularity) {
    this.state.granularity = granularity;
    await this._fetchData();
  }

  async applyCustomRange() {
    if (this.state.date_start && this.state.date_end) {
      this.state.period = "custom";
      await this._fetchData();
    }
  }

  async printOverview() {
    const reportData = {
      period: this.state.period,
      date_start: this.state.date_start || null,
      date_end: this.state.date_end || null,
      modality_id: this.state.modality_id || null,
      patient_sector: this.state.patient_sector || null,
      referring_doctor_id: this.state.referring_doctor_id || null,
      radiologist_id: this.state.radiologist_id || null,
      granularity: this.state.granularity || "daily",
    };
    const action = await this.orm.call(
      "radiology.analytics.dashboard",
      "action_print_overview_report",
      [],
      { report_data: reportData },
    );
    if (action) {
      await this.action.doAction(action);
    }
  }

  async printCommissions() {
    const reportData = {
      period: this.state.period,
      date_start: this.state.date_start || null,
      date_end: this.state.date_end || null,
      radiologist_id: this.state.radiologist_id || null,
      modality_id: this.state.modality_id || null,
      patient_sector: this.state.patient_sector || null,
    };
    const action = await this.orm.call(
      "radiology.analytics.dashboard",
      "action_print_commissions_report",
      [],
      { report_data: reportData },
    );
    if (action) {
      await this.action.doAction(action);
    }
  }

  setPivotMode(mode) {
    this.state.pivotMode = mode;
  }

  setPivotMetric(metric) {
    this.state.pivotMetric = metric;
  }

  formatCa(value) {
    if (!value) return "0";
    return Math.round(value).toLocaleString("fr-FR");
  }

  formatDateForDisplay(value) {
    if (!value) {
      return "";
    }
    const [year, month, day] = value.split("-");
    if (!year || !month || !day) {
      return value;
    }
    return `${day}/${month}/${year}`;
  }

  getPeriodButtonLabel() {
    if (
      this.state.period === "custom" &&
      this.state.date_start &&
      this.state.date_end
    ) {
      return `${this.formatDateForDisplay(this.state.date_start)} - ${this.formatDateForDisplay(this.state.date_end)}`;
    }
    return this.periods[this.state.period];
  }

  _destroyCharts() {
    Object.values(this.charts).forEach((chart) => {
      if (chart) chart.destroy();
    });
    this.charts = {};
  }

  _renderCharts() {
    this._destroyCharts();
    const data = this.state.data;
    if (!data) return;

    if (this.state.activeView === "overview" && this.chartRefs.caEvolution.el) {
      const ctx = this.chartRefs.caEvolution.el.getContext("2d");
      this.charts.caEvolution = new Chart(ctx, {
        type: "line",
        data: {
          labels: data.overview.ca_evolution_labels,
          datasets: [
            {
              label: "Chiffre d'Affaires",
              data: data.overview.ca_evolution_data,
              borderColor: "#13699b",
              backgroundColor: "rgba(19, 105, 155, 0.08)",
              borderWidth: 4,
              pointBackgroundColor: "#ffffff",
              pointBorderColor: "#13699b",
              pointBorderWidth: 2,
              pointRadius: 4,
              pointHoverRadius: 6,
              fill: true,
              tension: 0.45,
            },
          ],
        },
        options: {
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: "#2c2c2c",
              titleFont: { size: 14, weight: "bold" },
              padding: 12,
              cornerRadius: 8,
            },
          },
          scales: {
            x: {
              grid: { display: false },
              ticks: { color: "#8c8c8c", font: { size: 11 } },
            },
            y: {
              grid: { color: "rgba(0,0,0,0.03)", drawBorder: false },
              ticks: {
                color: "#8c8c8c",
                font: { size: 11 },
                callback: function (value) {
                  return value.toLocaleString() + " DH";
                },
              },
            },
          },
        },
      });
    }

    if (
      this.state.activeView === "overview" &&
      this.chartRefs.modalityChart.el
    ) {
      const ctx = this.chartRefs.modalityChart.el.getContext("2d");
      this.charts.modalityChart = new Chart(ctx, {
        type: "doughnut",
        data: {
          labels: data.overview.modality_data.map((m) => m.name),
          datasets: [
            {
              data: data.overview.modality_data.map((m) => m.ca),
              backgroundColor: data.overview.modality_data.map((m) => m.color),
              borderWidth: 0,
              hoverOffset: 15,
            },
          ],
        },
        options: {
          maintainAspectRatio: false,
          cutout: "75%",
          plugins: {
            legend: {
              display: true,
              position: "bottom",
              labels: {
                usePointStyle: true,
                padding: 15,
                font: { size: 11 },
              },
            },
            tooltip: {
              padding: 12,
              cornerRadius: 8,
              callbacks: {
                label: function (context) {
                  return (
                    context.label + ": " + context.raw.toLocaleString() + " DH"
                  );
                },
              },
            },
          },
        },
      });
    }

    if (this.state.activeView === "performance") {
      // 1. CA vs Charges Chart (Bar)
      if (this.chartRefs.caChargesChart.el) {
        const ctx = this.chartRefs.caChargesChart.el.getContext("2d");
        this.charts.caChargesChart = new Chart(ctx, {
          type: "bar",
          data: {
            labels: data.performance.historical.labels,
            datasets: [
              {
                label: "CA",
                data: data.performance.historical.ca,
                backgroundColor: "#13699b", // Medical Blue
                borderRadius: 4,
                barThickness: 25,
              },
              {
                label: "Charges",
                data: data.performance.historical.charges,
                backgroundColor: "#714B67", // Plum Specialty
                borderRadius: 4,
                barThickness: 25,
              },
            ],
          },
          options: {
            maintainAspectRatio: false,
            plugins: {
              legend: {
                position: "top",
                align: "end",
                labels: { boxWidth: 10, usePointStyle: true },
              },
              tooltip: {
                callbacks: {
                  label: (context) =>
                    context.dataset.label +
                    ": " +
                    context.raw.toLocaleString() +
                    " DH",
                },
              },
            },
            scales: {
              x: { grid: { display: false } },
              y: {
                grid: { color: "rgba(0,0,0,0.03)" },
                ticks: {
                  callback: (v) =>
                    v >= 1000 ? v / 1000 + "k" : v.toLocaleString(),
                },
              },
            },
          },
        });
      }

      // 2. Margin Chart (Line)
      if (this.chartRefs.marginChart.el) {
        const ctx = this.chartRefs.marginChart.el.getContext("2d");
        this.charts.marginChart = new Chart(ctx, {
          type: "line",
          data: {
            labels: data.performance.historical.labels,
            datasets: [
              {
                label: "Taux de marge",
                data: data.performance.historical.marge,
                borderColor: "#3fbca6", // Mint Healing
                backgroundColor: "rgba(63, 188, 166, 0.1)",
                borderWidth: 3,
                fill: true,
                tension: 0.4,
                pointRadius: 4,
                pointBackgroundColor: "#3fbca6",
              },
            ],
          },
          options: {
            maintainAspectRatio: false,
            plugins: {
              legend: { display: false },
              tooltip: {
                callbacks: {
                  label: (context) =>
                    context.dataset.label + ": " + context.raw + "%",
                },
              },
            },
            scales: {
              x: { grid: { display: false } },
              y: {
                min: 0,
                max: 100,
                ticks: { callback: (v) => v + "%" },
                grid: { color: "rgba(0,0,0,0.03)" },
              },
            },
          },
        });
      }
    }
  }
}

registry
  .category("actions")
  .add("odooapp_radiology_mdck_analytics.dashboard", RadiologyAnalyticsDashboard);
