"""FastAPI dependencies: the use cases and the presenter built on startup (``app.state``)."""

from typing import Annotated

from fastapi import Depends, Request

from app.services.deliver_search import DeliverSearchFacade
from app.services.follow_search import FollowSearchFacade
from app.services.presenter import SearchPresenter
from app.services.start_search import StartSearchFacade


def _start_search(request: Request) -> StartSearchFacade:
    """Returns the "consultar" use case."""

    return request.app.state.start_search


def _follow_search(request: Request) -> FollowSearchFacade:
    """Returns the "acompanhar" use case."""

    return request.app.state.follow_search


def _deliver_search(request: Request) -> DeliverSearchFacade:
    """Returns the "entregar à payments-api" use case."""

    return request.app.state.deliver_search


def _presenter(request: Request) -> SearchPresenter:
    """Returns the response presenter."""

    return request.app.state.presenter


StartSearchDep = Annotated[StartSearchFacade, Depends(_start_search)]
FollowSearchDep = Annotated[FollowSearchFacade, Depends(_follow_search)]
DeliverSearchDep = Annotated[DeliverSearchFacade, Depends(_deliver_search)]
PresenterDep = Annotated[SearchPresenter, Depends(_presenter)]
