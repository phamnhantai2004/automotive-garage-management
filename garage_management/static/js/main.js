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

    // Màn hình phụ xác nhận (Global Confirmation Modal) thay cho window.confirm()
    const confirmModalEl = document.getElementById('appConfirmModal');
    const confirmHeader = document.getElementById('appConfirmModalHeader');
    const confirmHeaderIcon = document.getElementById('appConfirmModalHeaderIcon');
    const confirmTitle = document.getElementById('appConfirmModalTitle');
    const confirmBodyIconWrap = document.getElementById('appConfirmBodyIconWrap');
    const confirmBodyIcon = document.getElementById('appConfirmBodyIcon');
    const confirmMessage = document.getElementById('appConfirmMessage');
    const confirmDetailBox = document.getElementById('appConfirmDetailBox');
    const confirmSubmitBtn = document.getElementById('appConfirmSubmitBtn');
    let pendingConfirmTarget = null;

    function configureConfirmTheme(el) {
        let theme = 'primary';
        let headerIcon = 'bi-shield-check';
        let bodyIcon = 'bi-question-circle-fill';
        let defaultTitle = 'Xác nhận thực hiện';
        let btnClass = 'btn-primary';

        if (el.classList.contains('btn-danger') || el.classList.contains('btn-outline-danger')) {
            theme = 'danger';
            headerIcon = 'bi-exclamation-triangle-fill';
            bodyIcon = 'bi-exclamation-triangle-fill';
            defaultTitle = 'Xác nhận thao tác quan trọng';
            btnClass = 'btn-danger';
        } else if (el.classList.contains('btn-warning') || el.classList.contains('btn-outline-warning')) {
            theme = 'warning';
            headerIcon = 'bi-exclamation-circle-fill';
            bodyIcon = 'bi-exclamation-circle-fill';
            defaultTitle = 'Xác nhận thay đổi trạng thái';
            btnClass = 'btn-warning text-dark';
        } else if (el.classList.contains('btn-success') || el.classList.contains('btn-outline-success')) {
            theme = 'success';
            headerIcon = 'bi-check-circle-fill';
            bodyIcon = 'bi-check-circle-fill';
            defaultTitle = 'Xác nhận hoàn tất';
            btnClass = 'btn-success';
        }

        if (confirmHeader) {
            confirmHeader.className = `modal-header py-3 px-4 bg-${theme} ${theme === 'warning' ? 'text-dark' : 'text-white'}`;
        }
        if (confirmHeaderIcon) {
            confirmHeaderIcon.className = `bi ${headerIcon} fs-4`;
        }
        if (confirmTitle) {
            confirmTitle.textContent = el.dataset.confirmTitle || el.getAttribute('title') || defaultTitle;
        }
        if (confirmBodyIconWrap) {
            confirmBodyIconWrap.className = `rounded-circle p-3 d-flex align-items-center justify-content-center flex-shrink-0 bg-${theme} bg-opacity-10 text-${theme}`;
        }
        if (confirmBodyIcon) {
            confirmBodyIcon.className = `bi ${bodyIcon} fs-2`;
        }
        if (confirmSubmitBtn) {
            confirmSubmitBtn.className = `btn ${btnClass} px-4 fw-bold shadow-sm`;
            const customBtnLabel = el.dataset.confirmBtn || 'Đồng ý xác nhận';
            confirmSubmitBtn.innerHTML = `<i class="bi bi-check2-circle me-1"></i>${customBtnLabel}`;
        }
    }

    document.querySelectorAll('[data-confirm]').forEach(function (el) {
        el.addEventListener('click', function (e) {
            if (el.dataset.confirmed === 'true') {
                el.dataset.confirmed = '';
                return;
            }

            // Kiểm tra hợp lệ của form trước khi mở màn hình phụ xác nhận
            if (el.form && typeof el.form.checkValidity === 'function') {
                if (!el.form.checkValidity()) {
                    el.form.reportValidity();
                    e.preventDefault();
                    return;
                }
            }

            e.preventDefault();
            e.stopPropagation();

            if (!confirmModalEl || !window.bootstrap) {
                if (window.confirm(el.dataset.confirm)) {
                    el.dataset.confirmed = 'true';
                    el.click();
                }
                return;
            }

            pendingConfirmTarget = el;
            configureConfirmTheme(el);

            if (confirmMessage) {
                confirmMessage.textContent = el.dataset.confirm;
            }
            if (confirmDetailBox) {
                if (el.dataset.confirmDetail) {
                    confirmDetailBox.innerHTML = el.dataset.confirmDetail;
                    confirmDetailBox.classList.remove('d-none');
                } else {
                    confirmDetailBox.innerHTML = '';
                    confirmDetailBox.classList.add('d-none');
                }
            }

            const modalInstance = bootstrap.Modal.getOrCreateInstance(confirmModalEl);
            modalInstance.show();
        });
    });

    if (confirmSubmitBtn && confirmModalEl) {
        confirmSubmitBtn.addEventListener('click', function () {
            if (!pendingConfirmTarget) return;
            const target = pendingConfirmTarget;
            pendingConfirmTarget = null;

            const modalInstance = bootstrap.Modal.getInstance(confirmModalEl);
            if (modalInstance) {
                modalInstance.hide();
            }

            if (target.tagName === 'A' && target.href) {
                window.location.href = target.href;
                return;
            }

            const form = target.form || target.closest('form');
            if (form) {
                // Giữ nguyên name & value của nút submit khi form gửi đi
                if (target.name) {
                    let hiddenInput = form.querySelector(`input[type="hidden"][data-confirm-proxy="1"][name="${target.name}"]`);
                    if (!hiddenInput) {
                        hiddenInput = document.createElement('input');
                        hiddenInput.type = 'hidden';
                        hiddenInput.name = target.name;
                        hiddenInput.setAttribute('data-confirm-proxy', '1');
                        form.appendChild(hiddenInput);
                    }
                    hiddenInput.value = target.value;
                }
                target.dataset.confirmed = 'true';
                if (typeof form.requestSubmit === 'function') {
                    form.requestSubmit(target);
                } else {
                    form.submit();
                }
            } else {
                target.dataset.confirmed = 'true';
                target.click();
            }
        });
    }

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

    // Hiển thị định dạng tiền tệ trực quan (1.230.000 ₫) ngay dưới các ô nhập số tiền
    const moneyInputs = document.querySelectorAll('input[name="amount"], input[name="reference_price"], input[name="unit_price"]');
    moneyInputs.forEach(function (input) {
        const preview = document.createElement('div');
        preview.className = 'money-live-preview';
        input.insertAdjacentElement('afterend', preview);

        function renderMoneyPreview() {
            const raw = (input.value || '').toString().trim();
            const num = parseFloat(raw);
            if (!raw || isNaN(num) || num <= 0) {
                preview.innerHTML = '<i class="bi bi-cash-coin"></i><span>Số tiền: <strong>0 ₫</strong></span>';
                return;
            }
            const formatted = new Intl.NumberFormat('vi-VN').format(Math.round(num)) + ' ₫';
            preview.innerHTML = `<i class="bi bi-cash-coin"></i><span>Hiển thị: <strong>${formatted}</strong></span>`;
        }

        input.addEventListener('input', renderMoneyPreview);
        input.addEventListener('change', renderMoneyPreview);
        renderMoneyPreview();
    });
});
