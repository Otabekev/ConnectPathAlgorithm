"""
HTTP endpoints under /api. Each one validates its inputs, then hands off to the
NetworkService. Interactive documentation for all of them is at /docs.

Input limits are deliberate:
  * k <= 10 and max_routes <= 100 keep responses small;
  * max_hops <= 6 matters more: DFS work grows EXPONENTIALLY with the hop
    limit (O(b^d)), so an unbounded value could stall the server.
"""
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.network import NetworkService
from app.schemas import GraphOut, PersonDetailOut, PersonOut, RoutesOut, SearchOut

router = APIRouter(prefix="/api")


def get_network(request: Request) -> NetworkService:
    if request.url.path.startswith("/personal/api/"):
        return request.app.state.personal.network()
    return request.app.state.network


Network = Annotated[NetworkService, Depends(get_network)]


@router.get("/people", response_model=list[PersonOut],
            summary="Find people by name prefix (BST)")
def find_people(
    net: Network,
    q: Annotated[str, Query(max_length=100, description="Name prefix; empty = everyone")] = "",
    limit: Annotated[int, Query(ge=1, le=1000)] = 10,
):
    return net.find_people(q, limit)


@router.get("/people/{person_id}", response_model=PersonDetailOut,
            summary="One profile with connections, strongest first (merge sort)")
def person_detail(person_id: int, net: Network):
    return net.person_detail(person_id)


@router.get("/graph", response_model=GraphOut, response_model_exclude_unset=True,
            summary="The whole network, for drawing the graph (optionally with BFS levels)")
def graph(
    net: Network,
    source: Annotated[int | None, Query(description="Add each person's BFS hop distance from this profile")] = None,
):
    return net.network(source)


@router.get("/routes", response_model=RoutesOut,
            summary="Shortest (BFS), strongest (Dijkstra), top-K (Yen) and DFS routes")
def routes(
    net: Network,
    source: Annotated[int, Query(description="Starting profile id")],
    target: Annotated[int, Query(description="Professional to reach")],
    k: Annotated[int, Query(ge=1, le=10, description="How many alternatives (Yen)")] = 5,
    max_hops: Annotated[int, Query(ge=1, le=6, description="DFS hop limit")] = 4,
    max_routes: Annotated[int, Query(ge=1, le=100, description="DFS route cap")] = 20,
):
    return net.routes(source, target, k, max_hops, max_routes)


@router.get("/performance", summary="Timing results written by perf/benchmark.py")
def performance(request: Request):
    """The benchmark's JSON as-is. Measured offline by `python -m perf.benchmark`;
    the app only serves the file, it never runs the benchmark on a request."""
    path = request.app.state.results_path
    if not path.exists():
        raise HTTPException(status_code=404,
                            detail="No benchmark results yet. Run: python -m perf.benchmark")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


@router.get("/search", response_model=SearchOut,
            summary="Search by job title or company, ranked by reachability")
def search(
    net: Network,
    source: Annotated[int, Query(description="Starting profile id")],
    q: Annotated[str, Query(min_length=1, max_length=100, description="Title or company")],
):
    return net.search(source, q)
