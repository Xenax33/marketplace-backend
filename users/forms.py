from django import forms
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm

from users.models import User


class AllUsersUniquenessMixin:
    def other_users(self):
        return User.all_objects.exclude(pk=self.instance.pk)

    def clean_phone_number(self):
        phone_number = self.cleaned_data['phone_number']
        if self.other_users().filter(phone_number=phone_number).exists():
            raise forms.ValidationError(
                'A user with this phone number already exists.'
            )
        return phone_number

    def clean_username(self):
        username = self.cleaned_data['username']
        if self.other_users().filter(username__iexact=username).exists():
            raise forms.ValidationError(
                'A user with this username already exists.'
            )
        return username


class UserCreationAdminForm(AllUsersUniquenessMixin, AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ('phone_number', 'username')


class UserChangeAdminForm(AllUsersUniquenessMixin, UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
