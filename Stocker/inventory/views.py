from django.shortcuts import render, redirect, get_object_or_404
from .models import Product,Category,Supplier
from .forms import ProductForm,SupplierForm,CategoryForm,CSVImportForm
from django.db.models import Q, Count, Sum
from django.core.paginator import Paginator
from datetime import date, timedelta
from django.db.models import Count
from django.contrib.auth.decorators import login_required
from django.contrib import messages 
from django.db.models.functions import Coalesce
import json
import csv, io
from django.http import HttpResponse
from datetime import datetime

# Create your views here.

@login_required
def product_list(request):
    query = request.GET.get("q")
    products = Product.objects.all()
    recent_products = Product.objects.order_by("-id")[:4]
    expiring_soon_list = Product.objects.filter(expiry_date__lte=date.today() + timedelta(days=30))
    low_stock = Product.objects.filter(stock_quantity__lte=10)

    filter_type = request.GET.get("filter")

    if filter_type == "low":
        products = Product.objects.filter(stock_quantity__lte=10)
    elif filter_type == "expiring":
        products = Product.objects.filter(expiry_date__lte=date.today() + timedelta(days=30))
    elif query:
        products = products.filter(
            Q(name__icontains=query) |
            Q(category__name__icontains=query) |
            Q(suppliers__name__icontains=query)
        ).distinct()

    paginator = Paginator(products, 4)
    page = request.GET.get("page")
    products_page = paginator.get_page(page)

    context = {
        "products": products_page,
        "recent_products": recent_products,
        "low_stock": low_stock.count(),
        "expiring_soon": expiring_soon_list.count(),
        "total_products": Product.objects.count(),
        "total_categories": Category.objects.count(),
        "total_suppliers": Supplier.objects.count(),
    }

    return render(request, "inventory/product_list.html", context)

    
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, "inventory/product_detail.html", {"product": product})


@login_required
def product_add(request):
    if not request.user.has_perm("inventory.add_product"):
        messages.warning(request, "You don't have permission to add products.")
        return redirect("inventory:product_list")

    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Product added successfully!")
            return redirect("inventory:product_list")
    else:
        form = ProductForm()
    return render(request, "inventory/product_form.html", {"form": form, "title": "Add Product"})


@login_required
def product_edit(request, pk):
    if not request.user.has_perm("inventory.change_product"):
        messages.warning(request, "You don't have permission to edit products.")
        return redirect("inventory:product_list")

    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if form.is_valid():
        form.save()
        messages.success(request, "Product updated successfully!")
        return redirect("inventory:product_list")
    return render(request, "inventory/product_form.html", {"form": form, "title": "Edit Product"})



@login_required
def product_delete(request, pk):
    if not request.user.has_perm("inventory.delete_product"):
        messages.warning(request, "You don't have permission to delete products.")
        return redirect("inventory:product_list")

    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        product.delete()
        messages.success(request, "Product deleted successfully!")
        return redirect("inventory:product_list")
    return render(request, "inventory/product_confirm_delete.html", {"product": product})

#------------Suppliers---------------

@login_required
def supplier_list(request):
    q = request.GET.get("q", "")
    suppliers = Supplier.objects.all()

    if q:
        suppliers = suppliers.filter(
            Q(name__icontains=q) |
            Q(email__icontains=q) |
            Q(phone__icontains=q)
        )

    #  key performsnce indicator per supplier
    suppliers = suppliers.annotate(
        product_count=Count("product", distinct=True),
        total_stock=Coalesce(Sum("product__stock_quantity"), 0),
        low_stock_count=Count("product", filter=Q(product__stock_quantity__lt=10), distinct=True),
    ).order_by("name")

    kpi = {
        "total_suppliers": Supplier.objects.count(),
        "with_low_stock": Supplier.objects.filter(product__stock_quantity__lt=10).distinct().count(),
        "total_products_linked": Product.objects.filter(suppliers__isnull=False).distinct().count(),
    }

    # Pagination
    from django.core.paginator import Paginator
    paginator = Paginator(suppliers, 6)
    page_number = request.GET.get("page")
    suppliers_page = paginator.get_page(page_number)

    chart_labels = [s.name for s in suppliers_page]
    chart_total  = [int(s.total_stock or 0) for s in suppliers_page]
    chart_low    = [int(s.low_stock_count or 0) for s in suppliers_page]

    return render(request, "inventory/supplier_list.html", {
        "suppliers": suppliers_page,
        "q": q, "kpi": kpi,
        "chart_labels_json": json.dumps(chart_labels),
        "chart_total_json": json.dumps(chart_total),
        "chart_low_json": json.dumps(chart_low),
    })

@login_required
def supplier_detail(request, pk):
    supplier = get_object_or_404(
        Supplier.objects.annotate(
            product_count=Count("product", distinct=True),
            total_stock=Coalesce(Sum("product__stock_quantity"), 0),
            low_stock_count=Count("product", filter=Q(product__stock_quantity__lt=10), distinct=True),
        ),
        pk=pk
    )

    # products provided by this supplier
    products = (Product.objects
                .filter(suppliers=supplier)
                .select_related("category")
                .order_by("-id"))

    return render(request, "inventory/supplier_detail.html", {
        "supplier": supplier,
        "products": products,
    })

@login_required
def supplier_add(request):
    if not request.user.has_perm("inventory.add_supplier"):
        messages.warning(request, "You don't have permission to add suppliers.")
        return redirect("inventory:supplier_list")

    if request.method == "POST":
        form = SupplierForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Supplier added successfully!")
            return redirect("inventory:supplier_list")
    else:
        form = SupplierForm()
    return render(request, "inventory/supplier_form.html", {"form": form, "title": "Add Supplier"})

@login_required
def supplier_edit(request, pk):
    if not request.user.has_perm("inventory.change_supplier"):
        messages.warning(request, "You don't have permission to edit suppliers.")
        return redirect("inventory:supplier_list")

    supplier = get_object_or_404(Supplier, pk=pk)
    form = SupplierForm(request.POST or None, request.FILES or None, instance=supplier)
    if form.is_valid():
        form.save()
        messages.success(request, "Supplier updated successfully!")
        return redirect("inventory:supplier_detail", pk=pk)
    return render(request, "inventory/supplier_form.html", {"form": form, "title": "Edit Supplier"})

@login_required
def supplier_delete(request, pk):
    if not request.user.has_perm("inventory.delete_supplier"):
        messages.warning(request, "You don't have permission to delete suppliers.")
        return redirect("inventory:supplier_list")

    supplier = get_object_or_404(Supplier, pk=pk)
    if request.method == "POST":
        supplier.delete()
        messages.success(request, "Supplier deleted successfully!")
        return redirect("inventory:supplier_list")
    return render(request, "inventory/supplier_confirm_delete.html", {"supplier": supplier})

#----------Catagories----------

@login_required
def category_list(request):
    q = request.GET.get("q", "")
    categories = Category.objects.all()

    if q:
        categories = categories.filter(Q(name__icontains=q))

    categories = categories.annotate(
        product_count=Count("product", distinct=True),
        total_stock=Coalesce(Sum("product__stock_quantity"), 0),
        low_stock_count=Count("product", filter=Q(product__stock_quantity__lt=10), distinct=True),
    ).order_by("name")

    kpi = {
        "total_categories": Category.objects.count(),
        "with_low_stock": Category.objects.filter(product__stock_quantity__lt=10).distinct().count(),
        "total_products": Product.objects.count(),
    }

    paginator = Paginator(categories, 6)
    categories_page = paginator.get_page(request.GET.get("page"))

    page_items = list(categories_page)
    chart_labels_json = json.dumps([c.name for c in page_items])
    chart_products_json = json.dumps([int(c.product_count or 0) for c in page_items])
    chart_low_json = json.dumps([int(c.low_stock_count or 0) for c in page_items])

    return render(request, "inventory/category_list.html", {
        "categories": categories_page,
        "q": q,
        "kpi": kpi,
        "chart_labels_json": chart_labels_json,
        "chart_products_json": chart_products_json,
        "chart_low_json": chart_low_json,
    })
    
    
@login_required
def category_detail(request, pk):
    category = get_object_or_404(
        Category.objects.annotate(
            product_count=Count("product", distinct=True),
            total_stock=Coalesce(Sum("product__stock_quantity"), 0),
            low_stock_count=Count("product", filter=Q(product__stock_quantity__lt=10), distinct=True),
        ),
        pk=pk
    )

    products = (Product.objects
                .filter(category=category)
                .select_related("category")
                .prefetch_related("suppliers")
                .order_by("-id"))

    return render(request, "inventory/category_detail.html", {
        "category": category,
        "products": products,
    })
    
    
@login_required
def category_add(request):
    if not request.user.has_perm("inventory.add_category"):
        messages.warning(request, "You don't have permission to add categories.")
        return redirect("inventory:category_list")

    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category added successfully!")
        return redirect("inventory:category_list")
    return render(request, "inventory/category_form.html", {"form": form, "title": "Add Category"})


@login_required
def category_edit(request, pk):
    if not request.user.has_perm("inventory.change_category"):
        messages.warning(request, "You don't have permission to edit categories.")
        return redirect("inventory:category_list")

    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category updated successfully!")
        return redirect("inventory:category_detail", pk=pk)
    return render(request, "inventory/category_form.html", {"form": form, "title": "Edit Category"})


@login_required
def category_delete(request, pk):
    if not request.user.has_perm("inventory.delete_category"):
        messages.warning(request, "You don't have permission to delete categories.")
        return redirect("inventory:category_list")

    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        category.delete()
        messages.success(request, "Category deleted successfully!")
        return redirect("inventory:category_list")
    return render(request, "inventory/category_confirm_delete.html", {"category": category})


@login_required
def products_csv_export(request):
    if not request.user.has_perm("inventory.delete_product"):
        messages.warning(request, "Only managers can export all products.")
        return redirect("inventory:product_list")

    qs = Product.objects.select_related("category").prefetch_related("suppliers").order_by("name")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="Myproducts.csv"'
    writer = csv.writer(response)
    writer.writerow([
        "name", "category", "price", "stock_quantity",
        "expiry_date", "suppliers", "description"
    ])

    for p in qs:
        suppliers = ";".join(p.suppliers.values_list("name", flat=True))
        expiry = p.expiry_date.isoformat() if p.expiry_date else ""
        writer.writerow([
            p.name,
            p.category.name if p.category else "",
            f"{p.price}",
            p.stock_quantity,
            expiry,
            suppliers,
            (p.description or "").replace("\n", " ").strip(),
        ])
    return response

@login_required
def products_csv_import(request):
    # manager/admin only
    if not request.user.has_perm("inventory.delete_product"):
        messages.warning(request, "Only managers can import products via CSV.")
        return redirect("inventory:product_list")

    if request.method == "POST":
        form = CSVImportForm(request.POST, request.FILES)
        if form.is_valid():
            f = form.cleaned_data["file"]
            try:
                decoded = f.read().decode("utf-8")
            except UnicodeDecodeError:
                messages.error(request, "Please upload a UTF-8 encoded CSV.")
                return redirect("products_csv_import")

            reader = csv.DictReader(io.StringIO(decoded))
            required = {"name", "category"}
            if not reader.fieldnames or not required.issubset(set(h.strip() for h in reader.fieldnames)):
                messages.error(request, "CSV must include at least: name, category.")
                return redirect("products_csv_import")

            created, skipped, errors = 0, 0, 0
            for i, row in enumerate(reader, start=2):
                try:
                    name = (row.get("name") or "").strip()
                    cat_name = (row.get("category") or "").strip()
                    if not name or not cat_name:
                        raise ValueError("name and category are required")

                    if Product.objects.filter(name__iexact=name).exists():
                        skipped += 1
                        continue

                    try:
                        category = Category.objects.get(name__iexact=cat_name)
                    except Category.DoesNotExist:
                        raise ValueError(f"Category '{cat_name}' not found")

                    price_raw  = (row.get("price") or "").strip()
                    stock_raw  = (row.get("stock_quantity") or "").strip()
                    expiry_raw = (row.get("expiry_date") or row.get("expiry_date(YYYY-MM-DD)") or "").strip()
                    suppliers_raw = (row.get("suppliers") or row.get("suppliers(; separated)") or "").strip()
                    desc = (row.get("description") or "").strip()

                    price = float(price_raw) if price_raw else 0.0
                    stock = int(stock_raw) if stock_raw else 0
                    expiry_date = datetime.strptime(expiry_raw, "%Y-%m-%d").date() if expiry_raw else None

                    product = Product.objects.create(
                        name=name,
                        category=category,
                        price=price,
                        stock_quantity=stock,
                        expiry_date=expiry_date,
                        description=desc,
                    )

                    if suppliers_raw:
                        names = [s.strip() for s in suppliers_raw.split(";") if s.strip()]
                        if names:
                            existing = Supplier.objects.filter(name__iregex=r"^(" + "|".join(
                                [s.replace("(", r"\(").replace(")", r"\)").replace("+", r"\+").replace(".", r"\.") for s in names]
                            ) + r")$", )
                            product.suppliers.clear()
                            for sname in names:
                                try:
                                    sup = Supplier.objects.get(name__iexact=sname)
                                    product.suppliers.add(sup)
                                except Supplier.DoesNotExist:
                                    pass

                    created += 1

                except Exception:
                    errors += 1
                    continue

            messages.success(request, f"Import finished. Created: {created}, Skipped (duplicates): {skipped}, Errors: {errors}")
            return redirect("inventory:product_list")
    else:
        form = CSVImportForm()

    return render(request, "inventory/products_import.html", {"form": form, "title": "Import Products CSV"})
