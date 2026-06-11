from django.contrib import admin
from .models import User, sections, Products, ProductImage, Cart, Payment, Order, Variant

admin.site.register(User)
admin.site.register(sections)
admin.site.register(Payment)
admin.site.register(Cart)

class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 3  # 3 حقول صور فاضية

class VariantInline(admin.TabularInline):
    model = Variant
    extra = 2  # 2 variants (سايز + لون) فاضية

@admin.register(Products)
class ProductAdmin(admin.ModelAdmin):
    inlines = [ProductImageInline, VariantInline]  # ✅ أضفت VariantInline
    list_display = ('name', 'price', 'price_after_discount', 'section')  # ✅ أضفت price_after_discount
    list_filter = ['section']
    search_fields = ['name']

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_id', 'user', 'order_status', 'payment_method')
    list_filter = ('order_status', 'payment_method')