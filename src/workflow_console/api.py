from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

import uvicorn
from fastapi import Depends, FastAPI, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from workflow_console.domain import (
    ConcurrentUpdateError,
    InvalidTransitionError,
    WorkflowNotFoundError,
    WorkflowStatus,
)
from workflow_console.repository import SQLiteWorkflowRepository
from workflow_console.schemas import (
    CreateWorkflowRequest,
    ErrorResponse,
    HealthResponse,
    TransitionRequest,
    WorkflowEventResponse,
    WorkflowResponse,
)
from workflow_console.service import WorkflowService

DEFAULT_DATABASE_PATH = Path("data/workflows.db")


def get_service(request: Request) -> WorkflowService:
    return request.app.state.service


ServiceDependency = Annotated[WorkflowService, Depends(get_service)]


def create_app(database_path: str | Path | None = None) -> FastAPI:
    configured_path = database_path or os.getenv("WORKFLOW_DATABASE_PATH", DEFAULT_DATABASE_PATH)
    repository = SQLiteWorkflowRepository(configured_path)
    service = WorkflowService(repository)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        repository.initialize()
        yield

    application = FastAPI(
        title="Workflow Lifecycle Console API",
        version="0.1.0",
        description="Local demonstration of validated workflow transitions and SQL persistence.",
        lifespan=lifespan,
    )
    application.state.repository = repository
    application.state.service = service

    @application.exception_handler(WorkflowNotFoundError)
    async def not_found_handler(_: Request, exc: WorkflowNotFoundError) -> JSONResponse:
        return error_response(status.HTTP_404_NOT_FOUND, "workflow_not_found", str(exc))

    @application.exception_handler(InvalidTransitionError)
    async def invalid_transition_handler(
        _: Request, exc: InvalidTransitionError
    ) -> JSONResponse:
        return error_response(status.HTTP_409_CONFLICT, "invalid_transition", str(exc))

    @application.exception_handler(ConcurrentUpdateError)
    async def concurrent_update_handler(_: Request, exc: ConcurrentUpdateError) -> JSONResponse:
        return error_response(status.HTTP_409_CONFLICT, "concurrent_update", str(exc))

    @application.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        first_error = exc.errors()[0]
        location = ".".join(str(part) for part in first_error["loc"] if part != "body")
        message = first_error["msg"]
        if location:
            message = f"{location}: {message}"
        return error_response(422, "validation_error", message)

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health(service: ServiceDependency) -> HealthResponse:
        service.repository.ping()
        return HealthResponse(status="ok", database="sqlite")

    @application.post(
        "/workflows",
        response_model=WorkflowResponse,
        status_code=status.HTTP_201_CREATED,
        responses={422: {"model": ErrorResponse}},
        tags=["workflows"],
    )
    def create_workflow(
        body: CreateWorkflowRequest, service: ServiceDependency
    ) -> WorkflowResponse:
        return WorkflowResponse.model_validate(service.create(body.name, body.payload))

    @application.get(
        "/workflows",
        response_model=list[WorkflowResponse],
        responses={422: {"model": ErrorResponse}},
        tags=["workflows"],
    )
    def list_workflows(
        service: ServiceDependency,
        workflow_status: Annotated[WorkflowStatus | None, Query(alias="status")] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[WorkflowResponse]:
        workflows = service.list(status=workflow_status, limit=limit, offset=offset)
        return [WorkflowResponse.model_validate(item) for item in workflows]

    @application.get(
        "/workflows/{workflow_id}",
        response_model=WorkflowResponse,
        responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
        tags=["workflows"],
    )
    def get_workflow(workflow_id: UUID, service: ServiceDependency) -> WorkflowResponse:
        return WorkflowResponse.model_validate(service.get(str(workflow_id)))

    @application.post(
        "/workflows/{workflow_id}/transitions",
        response_model=WorkflowResponse,
        responses={
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
        },
        tags=["workflows"],
    )
    def transition_workflow(
        workflow_id: UUID, body: TransitionRequest, service: ServiceDependency
    ) -> WorkflowResponse:
        workflow = service.transition(str(workflow_id), body.target_status, body.note)
        return WorkflowResponse.model_validate(workflow)

    @application.get(
        "/workflows/{workflow_id}/events",
        response_model=list[WorkflowEventResponse],
        responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
        tags=["workflows"],
    )
    def list_events(
        workflow_id: UUID, service: ServiceDependency
    ) -> list[WorkflowEventResponse]:
        events = service.events(str(workflow_id))
        return [WorkflowEventResponse.model_validate(item) for item in events]

    return application


def error_response(http_status: int, code: str, message: str) -> JSONResponse:
    content = {"error": {"code": code, "message": message}}
    return JSONResponse(status_code=http_status, content=content)


app = create_app()


def run() -> None:
    uvicorn.run("workflow_console.api:app", host="127.0.0.1", port=8000)
