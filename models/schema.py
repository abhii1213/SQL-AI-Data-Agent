from typing import Annotated, Any, Literal
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class SQLAgentState(BaseModel):
    messages: Annotated[list, add_messages] = Field(
        default_factory=list, description="Conversation message history"
    )
    user_question: str = Field(..., description="Latest raw question from the user")
    curated_ques: str = Field(default="", description="Standalone refined question")
    schema_context: str = Field(default="", description="PostgreSQL schema summary")
    generated_sql_query: str = Field(default="", description="Generated PostgreSQL query")
    is_safe: Literal["Yes", "No"] = Field(default="No", description="Safety verdict")
    safety_comments: str = Field(default="", description="Reason for safety verdict")
    sql_error: str = Field(default="", description="Last PostgreSQL execution error, if any")
    retry_count: int = Field(default=0, description="Number of SQL self-correction retries")
    execution_result: dict[str, Any] = Field(
        default_factory=dict, description="Structured result from DatabaseUtil.execute_sql"
    )
    final_answer: str = Field(default="", description="User-friendly final answer")


class JudgeSchema(BaseModel):
    answer: Literal["Yes", "No"] = Field(
        ..., description="'Yes' if the SQL query is strictly read-only and safe, else 'No'"
    )
    comments: str = Field(..., description="Brief explanation of the safety decision")
