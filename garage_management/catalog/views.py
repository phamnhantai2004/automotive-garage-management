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
    """US-06: Danh sách danh mục Dịch vụ & Phụ tùng (tất cả vai trò xem được)."""
    from django.db.models import Q

    kind_filter = request.GET.get("kind", "")
    mandatory_filter = request.GET.get("mandatory", "")
    active_filter = request.GET.get("active", "1")
    search_query = request.GET.get("q", "").strip()

    # Sắp xếp Dịch vụ (SERVICE) lên trước Phụ tùng (PART), ưu tiên mục Bắt buộc trước
    qs = CatalogItem.objects.all().order_by("-kind", "-is_mandatory", "code")
    if active_filter == "1":
        qs = qs.filter(is_active=True)

    # Đếm thống kê theo trạng thái lọc hiện tại
    total_count = qs.count()
    service_count = qs.filter(kind=CatalogItem.KIND_SERVICE).count()
    part_count = qs.filter(kind=CatalogItem.KIND_PART).count()
    mandatory_count = qs.filter(is_mandatory=True).count()
    optional_count = qs.filter(is_mandatory=False).count()

    if kind_filter in ("SERVICE", "PART"):
        qs = qs.filter(kind=kind_filter)
    if mandatory_filter == "1":
        qs = qs.filter(is_mandatory=True)
    elif mandatory_filter == "0":
        qs = qs.filter(is_mandatory=False)
    if search_query:
        qs = qs.filter(
            Q(code__icontains=search_query) | Q(name__icontains=search_query)
        )

    services_list = qs.filter(kind=CatalogItem.KIND_SERVICE)
    parts_list = qs.filter(kind=CatalogItem.KIND_PART)

    paginator = Paginator(qs, 100)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "catalog/catalog_list.html", {
        "page": page,
        "services_list": services_list,
        "parts_list": parts_list,
        "total_count": total_count,
        "service_count": service_count,
        "part_count": part_count,
        "mandatory_count": mandatory_count,
        "optional_count": optional_count,
        "kind_filter": kind_filter,
        "mandatory_filter": mandatory_filter,
        "active_filter": active_filter,
        "search_query": search_query,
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
