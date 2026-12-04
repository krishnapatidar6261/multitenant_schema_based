from django.urls import path

from .views import BlogPostDetailView, BlogPostListCreateView

urlpatterns = [
    path("posts/", BlogPostListCreateView.as_view()),
    path("posts/<uuid:pk>/", BlogPostDetailView.as_view()),
]
