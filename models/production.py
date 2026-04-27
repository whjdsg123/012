from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Text
from sqlalchemy.orm import relationship
from database import Base
import enum


class RecipeStatus(enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    PENDING_REVIEW = "pending_review"
    REVIEWING = "reviewing"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ProductionPlanStatus(enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ProductionTaskStatus(enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class DifficultyLevel(enum.Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Recipe(Base):
    __tablename__ = 'recipes'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, index=True)
    code = Column(String(50), unique=True, index=True)
    description = Column(Text)
    category = Column(String(50))
    cuisine_type = Column(String(50))
    creator_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    status = Column(Enum(RecipeStatus), default=RecipeStatus.DRAFT)
    difficulty = Column(Enum(DifficultyLevel), default=DifficultyLevel.MEDIUM)
    prep_time_minutes = Column(Integer)
    cook_time_minutes = Column(Integer)
    servings = Column(Integer, default=1)
    calories_per_serving = Column(Numeric(8, 2))
    protein_per_serving = Column(Numeric(8, 2))
    carbs_per_serving = Column(Numeric(8, 2))
    fat_per_serving = Column(Numeric(8, 2))
    sodium_per_serving = Column(Numeric(8, 2))
    dietary_tags = Column(String(500))
    image_url = Column(String(255))
    video_url = Column(String(255))
    instructions = Column(Text)
    tips = Column(Text)
    version = Column(Integer, default=1)
    parent_recipe_id = Column(Integer, ForeignKey('recipes.id'))
    is_original = Column(Boolean, default=True)
    review_comment = Column(Text)
    reviewed_by_id = Column(Integer, ForeignKey('users.id'))
    reviewed_at = Column(DateTime)
    published_at = Column(DateTime)
    is_featured = Column(Boolean, default=False)
    rating = Column(Numeric(3, 1), default=0.0)
    review_count = Column(Integer, default=0)
    use_count = Column(Integer, default=0)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    creator = relationship('User', back_populates='recipes')
    ingredients = relationship('RecipeIngredient', back_populates='recipe', cascade='all, delete-orphan')
    production_plans = relationship('ProductionPlan', back_populates='recipe')
    menu_items = relationship('MenuItem', back_populates='recipe')
    reviews = relationship('RecipeReview', back_populates='recipe')
    similarities = relationship('RecipeSimilarity', foreign_keys='RecipeSimilarity.recipe_id', back_populates='recipe')
    similar_recipes = relationship('RecipeSimilarity', foreign_keys='RecipeSimilarity.similar_recipe_id', back_populates='similar_recipe_ref')


class RecipeIngredient(Base):
    __tablename__ = 'recipe_ingredients'

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(Integer, ForeignKey('recipes.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    quantity = Column(Numeric(10, 4), nullable=False)
    unit = Column(String(20))
    notes = Column(String(255))
    is_optional = Column(Boolean, default=False)
    substitute_ingredient_id = Column(Integer, ForeignKey('ingredients.id'))
    substitute_quantity = Column(Numeric(10, 4))
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)

    recipe = relationship('Recipe', back_populates='ingredients')
    ingredient = relationship('Ingredient', back_populates='recipe_ingredients')


class ProductionPlan(Base):
    __tablename__ = 'production_plans'

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_no = Column(String(50), unique=True, nullable=False, index=True)
    plan_date = Column(Date, nullable=False, index=True)
    recipe_id = Column(Integer, ForeignKey('recipes.id'), nullable=False)
    title = Column(String(200))
    description = Column(Text)
    status = Column(Enum(ProductionPlanStatus), default=ProductionPlanStatus.DRAFT)
    planned_quantity = Column(Numeric(10, 2), nullable=False)
    unit = Column(String(20))
    expected_yield = Column(Numeric(10, 2))
    actual_yield = Column(Numeric(10, 2))
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    actual_start_time = Column(DateTime)
    actual_end_time = Column(DateTime)
    creator_id = Column(Integer, ForeignKey('users.id'))
    chef_in_charge_id = Column(Integer, ForeignKey('users.id'))
    approved_by_id = Column(Integer, ForeignKey('users.id'))
    approved_at = Column(DateTime)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    recipe = relationship('Recipe', back_populates='production_plans')
    tasks = relationship('ProductionTask', back_populates='plan', cascade='all, delete-orphan')
    records = relationship('ProductionRecord', back_populates='plan')


class ProductionTask(Base):
    __tablename__ = 'production_tasks'

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_id = Column(Integer, ForeignKey('production_plans.id'), nullable=False)
    task_name = Column(String(200), nullable=False)
    description = Column(Text)
    status = Column(Enum(ProductionTaskStatus), default=ProductionTaskStatus.PENDING)
    assigned_to_id = Column(Integer, ForeignKey('users.id'))
    sort_order = Column(Integer, default=0)
    estimated_duration_minutes = Column(Integer)
    actual_duration_minutes = Column(Integer)
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    dependencies = Column(String(500))
    equipment_needed = Column(String(500))
    safety_notes = Column(Text)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    plan = relationship('ProductionPlan', back_populates='tasks')


class ProductionRecord(Base):
    __tablename__ = 'production_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_id = Column(Integer, ForeignKey('production_plans.id'), nullable=False)
    record_date = Column(DateTime, nullable=False)
    operator_id = Column(Integer, ForeignKey('users.id'))
    action = Column(String(100), nullable=False)
    details = Column(Text)
    temperature = Column(Numeric(5, 2))
    ph_value = Column(Numeric(4, 2))
    batch_no = Column(String(50))
    quality_check_result = Column(String(200))
    quality_check_notes = Column(Text)
    images = Column(String(500))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    plan = relationship('ProductionPlan', back_populates='records')
