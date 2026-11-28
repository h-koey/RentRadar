from django.contrib import admin
from .models import UserPreferences, Favorite

# Register your models here.
admin.site.register(UserPreferences)
admin.site.register(Favorite)