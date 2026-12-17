from __future__ import annotations

from agentic_sdk.contracts import ErrorResponse
from fastapi import APIRouter, Depends

from ..domain.errors import not_implemented
from .deps import require_user
from .schemas import ItemFeedbackRequest, ItemFeedbackResponse

router = APIRouter(
    prefix="/api/v1",
    tags=["items"],
    dependencies=[Depends(require_user)],
)


@router.post(
    "/items/{item_id}/feedback",
    response_model=ItemFeedbackResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def submit_item_feedback(item_id: str, payload: ItemFeedbackRequest) -> ItemFeedbackResponse:
    raise not_implemented("Item feedback")
