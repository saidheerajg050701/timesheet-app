from django.urls import path

from apps.projects import views

urlpatterns = [
    path("projects/add/", views.add, name="project_add"),  # from a week grid (D-218)
    path("projects/tasks/", views.task_options, name="task_options"),  # the task box (D-224)
    path("projects/tasks/add/", views.task_add, name="task_add"),  # from a week grid (D-224)
]
