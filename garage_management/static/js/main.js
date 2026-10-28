// GaraManager – Main JS
'use strict';

// Auto-dismiss alerts after 5 seconds
document.addEventListener('DOMContentLoaded', function () {
    const alerts = document.querySelectorAll('.alert.alert-dismissible.fade.show');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
            bsAlert.close();
        }, 5000);
    });

    // Confirm dialogs for destructive actions
    document.querySelectorAll('[data-confirm]').forEach(function (el) {
        el.addEventListener('click', function (e) {
            if (!confirm(el.dataset.confirm)) {
                e.preventDefault();
            }
        });
    });

    // Disable submit buttons on form submission (prevent double-submit)
    document.querySelectorAll('form').forEach(function (form) {
        form.addEventListener('submit', function () {
            const submitBtns = form.querySelectorAll('[type="submit"]');
            submitBtns.forEach(function (btn) {
                btn.disabled = true;
                if (btn.dataset.loadingText) {
                    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>' + btn.dataset.loadingText;
                }
            });
        });
    });

    // Add fade-in-up animation to cards
    const cards = document.querySelectorAll('.card, .stat-card');
    cards.forEach(function (card, i) {
        card.style.opacity = '0';
        card.style.transform = 'translateY(20px)';
        setTimeout(function () {
            card.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
            card.style.opacity = '1';
            card.style.transform = 'translateY(0)';
            setTimeout(function () {
                card.style.transform = '';
            }, 450);
        }, 50 + i * 60);
    });

    // Status chip color mapping
    const statusMap = {
        'PENDING': 'status-pending',
        'CONFIRMED': 'status-confirmed',
        'RECEIVED': 'status-received',
        'CANCELLED': 'status-cancelled',
        'REPAIRING': 'status-repairing',
        'READY': 'status-ready',
        'DELIVERED': 'status-delivered',
    };

    document.querySelectorAll('[data-status]').forEach(function (el) {
        const cls = statusMap[el.dataset.status];
        if (cls) el.classList.add(cls);
    });
});
