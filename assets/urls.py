
from rest_framework.routers import DefaultRouter
from assets.api_views import (
    EquipmentViewSet,
    FunctionalLocationViewSet,
)

router = DefaultRouter()

router.register(
    r"equipment",
    EquipmentViewSet,
    basename="equipment",
)

router.register(
    r"functional-locations",
    FunctionalLocationViewSet,
    basename="functional-location",
)

urlpatterns = router.urls
