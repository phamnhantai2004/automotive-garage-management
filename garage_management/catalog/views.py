"""
catalog/views.py – Views cho quản lý danh mục dịch vụ & kho phụ tùng (US-06, US-25).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import require_manager
from garage_management.api_utils import BusinessError

from .forms import CatalogItemForm
from .models import CatalogItem, StockMovement
from .services import adjust_part_stock


@login_required
def catalog_list_view(request):
    """US-06 & US-25: Danh sách danh mục Dịch vụ & Phụ tùng (chỉ dành cho Quản lý, Kỹ thuật viên và Admin)."""
    if request.user.role == "customer" and not request.user.is_superuser:
        messages.error(request, "Bạn không có quyền truy cập danh mục dịch vụ và phụ tùng.")
        return redirect("core:home")

    kind_filter = request.GET.get("kind", "")
    mandatory_filter = request.GET.get("mandatory", "")
    active_filter = request.GET.get("active", "1")
    stock_filter = request.GET.get("stock", "")
    search_query = request.GET.get("q", "").strip()

    # Sắp xếp Dịch vụ (SERVICE) lên trước Phụ tùng (PART), ưu tiên mục Bắt buộc trước
    qs = CatalogItem.objects.all().order_by("-kind", "-is_mandatory", "code")
    if active_filter == "1":
        qs = qs.filter(is_active=True)

    # Danh sách phụ tùng đang cảnh báo tồn kho thấp
    low_stock_items = CatalogItem.objects.filter(
        kind=CatalogItem.KIND_PART,
        is_active=True,
        stock_quantity__lte=F("low_stock_threshold"),
    ).order_by("stock_quantity", "code")
    low_stock_count = low_stock_items.count()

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
    if stock_filter == "low":
        qs = qs.filter(
            kind=CatalogItem.KIND_PART,
            stock_quantity__lte=F("low_stock_threshold"),
        )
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
        "low_stock_items": low_stock_items,
        "low_stock_count": low_stock_count,
        "total_count": total_count,
        "service_count": service_count,
        "part_count": part_count,
        "mandatory_count": mandatory_count,
        "optional_count": optional_count,
        "kind_filter": kind_filter,
        "mandatory_filter": mandatory_filter,
        "active_filter": active_filter,
        "stock_filter": stock_filter,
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


@require_manager
def stock_adjust_view(request, pk):
    """US-25: Quản lý nhập/xuất/kiểm kê kho phụ tùng."""
    item = get_object_or_404(CatalogItem, pk=pk)
    if request.method == "POST":
        movement_type = request.POST.get("movement_type", StockMovement.MOVE_IN)
        quantity = request.POST.get("quantity", "0")
        note = request.POST.get("note", "")
        try:
            mv = adjust_part_stock(
                actor=request.user,
                item_id=item.pk,
                movement_type=movement_type,
                quantity=int(quantity),
                note=note,
            )
            messages.success(
                request,
                f"Đã cập nhật kho [{item.code}] {item.name}: {mv.get_movement_type_display()} ({mv.quantity:+d} {item.unit}) → Tồn hiện tại: {mv.stock_after} {item.unit}."
            )
        except (BusinessError, ValueError) as e:
            err_msg = e.message if isinstance(e, BusinessError) else "Số lượng nhập không hợp lệ."
            messages.error(request, err_msg)
    return redirect(f"{request.POST.get('next') or '/catalog/?kind=PART'}")


@require_manager
def stock_history_view(request):
    """US-25: Lịch sử nhập/xuất/biến động kho phụ tùng."""
    movements = StockMovement.objects.select_related("item", "order", "actor").order_by("-created_at", "-id")
    item_id = request.GET.get("item_id")
    if item_id:
        movements = movements.filter(item_id=item_id)
    paginator = Paginator(movements, 30)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "catalog/stock_history.html", {
        "page": page,
    })
