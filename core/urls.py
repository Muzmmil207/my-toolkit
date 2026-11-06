from django.urls import path
from core import views

urlpatterns = [
    path('', views.home, name='home'),
    path('saved-results/', views.saved_results, name='saved_results'),
    path('category/<str:category>/', views.category_view, name='category_view'),
]
