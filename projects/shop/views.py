from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status, serializers
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from .models import sections, Cart, Order, Products
from .serializers import SectionSerializer, CartSerializer, OrderSerializer, ProductSerializer
from .schemas import AnalysisResult
from google import genai
from google.genai import types
import os
import json

User = get_user_model()

GEMINI_API_KEY = "API_KEY"  # ← حطي مفتاحك الصحيح هنا

# ─────────────────────────────────────────
# Serializers مساعدة
# ─────────────────────────────────────────

class LoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()

class RegisterRequestSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()
    email = serializers.EmailField()

class AddToCartRequestSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(default=1)

class VtonUploadSerializer(serializers.Serializer):
    user_image = serializers.ImageField()
    cloth_image = serializers.ImageField()

# ─────────────────────────────────────────
# Views العادية
# ─────────────────────────────────────────

def product_list(request):
    products = Products.objects.all()
    all_sections = sections.objects.all()
    return render(request, 'shop/product_list.html', {
        'products': products,
        'sections': all_sections
    })

@api_view(['GET'])
@permission_classes([AllowAny])
def product_api_list(request):
    products = Products.objects.prefetch_related('images', 'variants').all()
    serializer = ProductSerializer(products, many=True, context={'request': request})
    return Response(serializer.data)

@api_view(['GET'])
@permission_classes([AllowAny])
def section_api_list(request):
    all_sections = sections.objects.all()
    serializer = SectionSerializer(all_sections, many=True)
    return Response(serializer.data)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_cart_api(request):
    try:
        cart = Cart.objects.get(user=request.user)
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)
    except Cart.DoesNotExist:
        return Response({"error": "السلة غير موجودة لهذا المستخدم"}, status=404)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_orders_api(request):
    orders = Order.objects.filter(user=request.user)
    serializer = OrderSerializer(orders, many=True, context={'request': request})
    return Response(serializer.data)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_to_cart_api(request):
    product_id = request.data.get('product_id')
    quantity_to_add = int(request.data.get('quantity', 1))

    product = get_object_or_404(Products, Products_id=product_id)
    cart, created = Cart.objects.get_or_create(user=request.user)

    if cart.products.filter(Products_id=product_id).exists():
        message = f"تم تحديث كمية {product.name} في السلة."
    else:
        cart.products.add(product)
        message = f"تمت إضافة {product.name} للسلة."

    cart.save()
    return Response({
        "status": "success",
        "message": message,
        "current_cart_count": cart.products.count()
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def checkout_api(request):
    user = request.user
    try:
        cart = Cart.objects.get(user=user)
        if not cart.products.exists():
            return Response({"error": "السلة فارغة، لا يمكنك إتمام الطلب"}, status=400)
    except Cart.DoesNotExist:
        return Response({"error": "لا توجد سلة لهذا المستخدم"}, status=404)

    with transaction.atomic():
        new_order = Order.objects.create(
            user=user,
            order_status='Pending',
            payment_method='Cash on Delivery'
        )
        total = 0
        for product in cart.products.all():
            new_order.order_items.add(product)
            total += product.price
        new_order.total_price = total
        new_order.save()
        cart.products.clear()
        cart.save()
        return Response({
            "status": "success",
            "message": "تم إتمام الطلب بنجاح!",
            "order_id": new_order.order_id,
            "total_amount": total
        }, status=status.HTTP_201_CREATED)

@api_view(['POST'])
@permission_classes([AllowAny])
def register_api(request):
    username = request.data.get('username')
    password = request.data.get('password')
    email = request.data.get('email')

    if User.objects.filter(username=username).exists():
        return Response({"error": "اسم المستخدم موجود مسبقاً"}, status=400)

    user = User.objects.create_user(username=username, password=password, email=email)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"message": "تم إنشاء الحساب بنجاح", "token": token.key}, status=201)

@api_view(['POST'])
@permission_classes([AllowAny])
def login_api(request):
    username = request.data.get('username')
    password = request.data.get('password')
    user = authenticate(username=username, password=password)
    if user:
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key})
    return Response({"error": "بيانات الدخول غير صحيحة"}, status=400)

# ─────────────────────────────────────────
# AI Views
# ─────────────────────────────────────────

@csrf_exempt
def fitviews(request):
    if request.method == 'POST':
        user_image = request.FILES.get('userImage')
        measurements = request.POST.get('measurements')

        if not user_image:
            return JsonResponse({"error": "No image provided"}, status=400)

        client = genai.Client(api_key=GEMINI_API_KEY)

        prompt = f"""
        Analyze the user's body from the image and these measurements: {measurements}.
        Return a JSON response strictly following the provided schema.
        Provide 3 styling tips in Arabic for the 'bodyTips' field.
        """

        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=[
                    types.Part.from_bytes(data=user_image.read(), mime_type='image/jpeg'),
                    prompt
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=AnalysisResult,
                ),
            )
            return JsonResponse(json.loads(response.text))
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({"error": "Only POST allowed"}, status=405)


class VtonPromptView(APIView):
    parser_classes = [MultiPartParser]

    def post(self, request):
        client = genai.Client(api_key=GEMINI_API_KEY)

        user_file = request.FILES.get('user_image')
        cloth_file = request.FILES.get('cloth_image')

        if not user_file or not cloth_file:
            return Response({"error": "Please upload both user and cloth images"}, status=400)

        try:
            user_img = types.Part.from_bytes(data=user_file.read(), mime_type='image/jpeg')
            cloth_img = types.Part.from_bytes(data=cloth_file.read(), mime_type='image/jpeg')

            prompt = (
                "You are a professional VTON (Virtual Try-On) assistant. "
                "Analyze the person's features and the clothing item provided. "
                "Generate a highly detailed English prompt for an AI image generator. "
                "The result must show the exact person from the first image wearing the exact clothing from the second image. "
                "Maintain body proportions and facial identity strictly."
            )

            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=[prompt, user_img, cloth_img]
            )
            return Response({"status": "success", "generated_prompt": response.text})
        except Exception as e:
            return Response({"error": str(e)}, status=500)