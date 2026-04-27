from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Text, Float
from sqlalchemy.orm import relationship
from database import Base
from models.production import RecipeStatus
import enum


class ReviewStatus(enum.Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_REVISION = "needs_revision"


class RecipeReview(Base):
    __tablename__ = 'recipe_reviews'

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(Integer, ForeignKey('recipes.id'), nullable=False)
    reviewer_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    review_round = Column(Integer, default=1)
    status = Column(Enum(ReviewStatus), default=ReviewStatus.PENDING)
    overall_rating = Column(Integer)
    taste_rating = Column(Integer)
    nutrition_rating = Column(Integer)
    difficulty_rating = Column(Integer)
    presentation_rating = Column(Integer)
    review_comment = Column(Text)
    positives = Column(Text)
    improvements = Column(Text)
    suggestions = Column(Text)
    is_duplicate = Column(Boolean, default=False)
    duplicate_recipe_ids = Column(String(500))
    duplicate_similarity_score = Column(Float)
    nutrition_analysis = Column(Text)
    nutrition_score = Column(Numeric(5, 2))
    ingredients_check = Column(Text)
    ingredients_issues = Column(Text)
    steps_check = Column(Text)
    steps_issues = Column(Text)
    safety_check = Column(Text)
    safety_issues = Column(Text)
    approval_decision = Column(Enum(RecipeStatus))
    approved_at = Column(DateTime)
    rejection_reason = Column(Text)
    revision_required = Column(Text)
    next_review_date = Column(DateTime)
    attachments = Column(String(500))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    recipe = relationship('Recipe', back_populates='reviews')
    reviewer = relationship('User', back_populates='recipe_reviews')


class RecipeSimilarity(Base):
    __tablename__ = 'recipe_similarities'

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(Integer, ForeignKey('recipes.id'), nullable=False)
    similar_recipe_id = Column(Integer, ForeignKey('recipes.id'), nullable=False)
    similarity_score = Column(Float, nullable=False)
    name_similarity = Column(Float, default=0.0)
    ingredients_similarity = Column(Float, default=0.0)
    instructions_similarity = Column(Float, default=0.0)
    category_similarity = Column(Float, default=0.0)
    matching_ingredients = Column(Text)
    is_duplicate_candidate = Column(Boolean, default=False)
    checked_by_id = Column(Integer, ForeignKey('users.id'))
    checked_at = Column(DateTime)
    is_verified_duplicate = Column(Boolean, default=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    recipe = relationship('Recipe', foreign_keys=[recipe_id], back_populates='similarities')
    similar_recipe_ref = relationship('Recipe', foreign_keys=[similar_recipe_id])
