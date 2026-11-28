from django.contrib import admin
from .models import (
    Apartment,
    LeaseRecord,
    Room,
    RoomPriceHistory,
    ApartmentCost,
    RentPrediction,
)

admin.site.register(Apartment)
admin.site.register(LeaseRecord)
admin.site.register(Room)
admin.site.register(RoomPriceHistory)
admin.site.register(ApartmentCost)
admin.site.register(RentPrediction)
