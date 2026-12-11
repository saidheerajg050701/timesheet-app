from django.urls import path

from apps.directory import views

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    path("signup/<str:token>/", views.signup_link, name="signup_link"),
    path("password/forgot/", views.forgot_password, name="forgot_password"),
    path("password/new/", views.reset_password, name="reset_password"),
    path("password/new/<str:token>/", views.reset_link, name="reset_link"),
    path("session/", views.session, name="session"),
    path("profile/", views.profile, name="profile"),
    path("styleguide/", views.styleguide, name="styleguide"),
    path("search/", views.palette_search, name="search"),
]
