from django import forms

from listings.models import Category


class CategoryAdminForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ('name', 'slug')

    def clean_slug(self):
        slug = self.cleaned_data['slug']
        slug_taken = (
            Category.all_objects.filter(slug=slug)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if slug_taken:
            raise forms.ValidationError(
                'A category with this slug already exists.'
            )
        return slug
