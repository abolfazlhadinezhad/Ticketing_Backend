from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers

from config.pagination import StandardPagination

from .models import Section, Subsection, UniversitySystem
from .routing import eligible_supporters, validate_route


class RouteInput(serializers.Serializer):
    system_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    subsection_id = serializers.UUIDField(required=False, allow_null=True)


class SystemFilter(serializers.Serializer):
    system_id = serializers.UUIDField(required=False)


class SectionFilter(serializers.Serializer):
    section_id = serializers.UUIDField(required=False)


class PersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    display_name = serializers.CharField()


class LabelSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class SystemSerializer(serializers.ModelSerializer):
    class Meta:
        model = UniversitySystem
        fields = ("id", "name", "slug", "description", "icon")


class SectionSerializer(serializers.ModelSerializer):
    system_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Section
        fields = ("id", "name", "slug", "description", "system_id")


class SubsectionSerializer(serializers.ModelSerializer):
    section_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Subsection
        fields = ("id", "name", "slug", "description", "section_id")


class CatalogList(generics.ListAPIView):
    pagination_class = StandardPagination

    def filters(self, serializer):
        params = serializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        return params.validated_data


class Systems(CatalogList):
    serializer_class = SystemSerializer
    queryset = UniversitySystem.objects.filter(is_active=True)


class Sections(CatalogList):
    serializer_class = SectionSerializer

    @extend_schema(parameters=[SystemFilter])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        filters = self.filters(SystemFilter)
        return Section.objects.filter(is_active=True, system__is_active=True, **filters)


class Subsections(CatalogList):
    serializer_class = SubsectionSerializer

    @extend_schema(parameters=[SectionFilter])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        filters = self.filters(SectionFilter)
        return Subsection.objects.filter(is_active=True, section__is_active=True, section__system__is_active=True, **filters)


class Assignees(CatalogList):
    serializer_class = PersonSerializer

    @extend_schema(parameters=[RouteInput])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return eligible_supporters(*validate_route(**self.filters(RouteInput)))
