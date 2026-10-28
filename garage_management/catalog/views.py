"""
catalog/views.py – Views cho quản lý danh mục (US-06).
Manager only.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import require_manager

from .forms import CatalogItemForm
from .models import CatalogItem


@login_required
def catalog_list_view(request):
    """US-06: Danh sách danh mục (tất cả vai trò xem được)."""
    kind_filter = request.GET.get("kind", "")
    active_filter = request.GET.get("active", "1")

    qs = CatalogItem.objects.all().order_by("kind", "code")
    if kind_filter in ("SERVICE", "PART"):
        qs = qs.filter(kind=kind_filter)
    if active_filter == "1":
        qs = qs.filter(is_active=True)

    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "catalog/catalog_list.html", {
        "page": page,
        "kind_filter": kind_filter,
        "active_filter": active_filter,
    })


@require_manager
def catalog_create_view(request):
    """US-06: Manager tạo mục danh mục mới."""
    form = CatalogItemForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        item = form.save()
        messages.success(request, f"Đã tạo danh mục [{item.code}] {item.name}.")
        return redirect("catalog:catalog_list")
    return render(request, "catalog/catalog_form.html", {"form": form, "action": "Tạo mới"})


@require_manager
def catalog_update_view(request, pk):
    """US-06: Manager cập nhật danh mục. Ngừng dùng thay vì xóa."""
    item = get_object_or_404(CatalogItem, pk=pk)
    form = CatalogItemForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Đã cập nhật [{item.code}] {item.name}.")
        return redirect("catalog:catalog_list")
    return render(request, "catalog/catalog_form.html", {
        "form": form,
        "item": item,
        "action": "Cập nhật",
    })
