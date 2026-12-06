from django import forms
from django.forms import formset_factory, inlineformset_factory

from .models import Apartment, Room


class ApartmentForm(forms.ModelForm):
    class Meta:
        model = Apartment
        fields = [
            "name",
            "street_address",
            "city",
            "zip_code",
            "rent_controlled",
        ]


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = [
            "unit_number",
            "bedroom_count",
            "bathroom_count",
            "square_footage",
            "current_monthly_rent",
            "max_occupancy",
        ]


RoomFormSet = inlineformset_factory(
    Apartment,
    Room,
    form=RoomForm,
    extra=0,
    min_num=1,
    validate_min=True,
    can_delete=False,
)

AdditionalRoomFormSet = formset_factory(
    RoomForm,
    extra=0,
    min_num=1,
    validate_min=True,
)
