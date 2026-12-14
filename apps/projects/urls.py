from django.urls import path

from apps.projects import views

urlpatterns = [
    path("projects/add/", views.add, name="project_add"),  # from a week grid (D-218)
]
