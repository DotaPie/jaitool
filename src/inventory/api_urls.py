# ---------------------------------------------------------------------------
# The API's routes, generated from api.ADDRESSES. Programs depend on them, so an address cannot move within v1.
# ---------------------------------------------------------------------------
from django.urls import path

from . import api

urlpatterns = [path("", api.index, name="api")]

# Without its last slash too: the site's redirect to the slash would turn a POST into a GET.
for _name, _route, _model, _view in api.ADDRESSES:
    urlpatterns += [path(_route.rstrip("/"), _view, {"model": _model}, name=_name),
                    path(_route, _view, {"model": _model}, name=_name)]
