from rest_framework.routers import SimpleRouter

from stores.views import StoreViewSet

router = SimpleRouter()
router.register("stores", StoreViewSet, basename="store")
urlpatterns = router.urls
