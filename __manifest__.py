{
    'name': 'Statistiques',
    'version': '18.0.1.0.0',
    'category': 'Healthcare/Radiology',
    'summary': 'Professional BI dashboard for radiology centers',
    'description': """
Advanced Radiology Analytics System
==================================
Professional analytics dashboard for monitoring radiology center performance.

Key Features:
-------------
*   **Performance KPIs**: Track revenue, margin, and equipment occupancy.
*   **Clinical Monitoring**: Specialized tracking for contrast agent usage.
*   **Operational Insights**: Monitor patient waiting times and modality breakdown.
*   **Referrer Analytics**: Track commissions and patient referrals.
    """,
    'author': 'Modoock',
    'website': 'https://www.modoock.com',
    'depends': [
        'base',
        'web',
        'sale',
        'account',
        'hr',
        'mail',
        'odooextra_radiology_mdck_product',
        'odooextra_healthcare_mdck_integration',
    ],
    'data': [
        'views/root_menus.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/radiology_analytics_defaults.xml',
        'views/hr_employee_views.xml',
        'views/radiostat_dashboard_views.xml',
        'views/radiology_night_shift_views.xml',
        'views/radiology_configuration_views.xml',
        'views/radiology_safe_views.xml',
        'views/radiology_cash_operation_views.xml',
        'views/radiology_bank_operation_views.xml',
        'wizard/radiology_commission_payment_wizard_view.xml',
        'report/radiology_report_paperformat.xml',
        'report/radiology_overview_report.xml',
        'report/radiology_commission_report.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/radiology_config_demo.xml',
        'demo/radiology_demo_data.xml',
        'demo/radiostat_demo_operations.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'odooapp_radiology_mdck_analytics/static/src/scss/radiostat_dashboard.scss',
            'odooapp_radiology_mdck_analytics/static/src/js/caisse_dashboard.js',
            'odooapp_radiology_mdck_analytics/static/src/js/radiostat_dashboard.js',
            'odooapp_radiology_mdck_analytics/static/src/xml/views/caisse.xml',
            'odooapp_radiology_mdck_analytics/static/src/xml/radiostat_dashboard.xml',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
