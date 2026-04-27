from typing import List, Optional, Tuple, Dict
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from models.production import (
    Recipe, RecipeStatus, RecipeIngredient, DifficultyLevel,
    ProductionPlan, ProductionPlanStatus, ProductionTask,
    ProductionTaskStatus, ProductionRecord
)
from models.inventory import Ingredient, Inventory
from datetime import datetime, date
from utils.helpers import generate_order_no


class ProductionService:
    def __init__(self, db: Session):
        self.db = db

    def create_recipe(self, name: str, creator_id: int,
                       category: str = None, cuisine_type: str = None,
                       description: str = None, prep_time_minutes: int = None,
                       cook_time_minutes: int = None, servings: int = 1,
                       calories_per_serving: float = None, protein_per_serving: float = None,
                       carbs_per_serving: float = None, fat_per_serving: float = None,
                       sodium_per_serving: float = None, dietary_tags: str = None,
                       image_url: str = None, video_url: str = None,
                       instructions: str = None, tips: str = None,
                       difficulty: DifficultyLevel = DifficultyLevel.MEDIUM) -> Recipe:
        if self.db.query(Recipe).filter(Recipe.name == name).first():
            raise ValueError(f"菜谱名称 '{name}' 已存在")
        
        recipe = Recipe(
            name=name,
            code=f"RC{datetime.now().strftime('%Y%m%d%H%M%S')}",
            category=category,
            cuisine_type=cuisine_type,
            description=description,
            creator_id=creator_id,
            status=RecipeStatus.DRAFT,
            difficulty=difficulty,
            prep_time_minutes=prep_time_minutes,
            cook_time_minutes=cook_time_minutes,
            servings=servings,
            calories_per_serving=calories_per_serving,
            protein_per_serving=protein_per_serving,
            carbs_per_serving=carbs_per_serving,
            fat_per_serving=fat_per_serving,
            sodium_per_serving=sodium_per_serving,
            dietary_tags=dietary_tags,
            image_url=image_url,
            video_url=video_url,
            instructions=instructions,
            tips=tips,
            version=1,
            is_original=True
        )
        
        self.db.add(recipe)
        self.db.commit()
        self.db.refresh(recipe)
        return recipe

    def add_recipe_ingredient(self, recipe_id: int, ingredient_id: int,
                               quantity: float, unit: str = None, notes: str = None,
                               is_optional: bool = False, substitute_ingredient_id: int = None,
                               substitute_quantity: float = None, sort_order: int = 0) -> RecipeIngredient:
        recipe = self.db.query(Recipe).filter(Recipe.id == recipe_id).first()
        if not recipe:
            raise ValueError("菜谱不存在")
        
        if recipe.status not in [RecipeStatus.DRAFT, RecipeStatus.REJECTED]:
            raise ValueError("只能修改草稿或被拒绝的菜谱")
        
        ingredient = self.db.query(Ingredient).filter(Ingredient.id == ingredient_id).first()
        if not ingredient:
            raise ValueError("食材不存在")
        
        existing = self.db.query(RecipeIngredient).filter(
            RecipeIngredient.recipe_id == recipe_id,
            RecipeIngredient.ingredient_id == ingredient_id
        ).first()
        
        if existing:
            raise ValueError("该食材已在菜谱中")
        
        recipe_ingredient = RecipeIngredient(
            recipe_id=recipe_id,
            ingredient_id=ingredient_id,
            quantity=quantity,
            unit=unit or ingredient.unit.value,
            notes=notes,
            is_optional=is_optional,
            substitute_ingredient_id=substitute_ingredient_id,
            substitute_quantity=substitute_quantity,
            sort_order=sort_order
        )
        
        self.db.add(recipe_ingredient)
        self.db.commit()
        self.db.refresh(recipe_ingredient)
        return recipe_ingredient

    def get_recipe_by_id(self, recipe_id: int) -> Optional[Recipe]:
        return self.db.query(Recipe).filter(Recipe.id == recipe_id).first()

    def get_published_recipes(self, category: str = None, cuisine_type: str = None,
                                difficulty: DifficultyLevel = None, page: int = 1,
                                page_size: int = 20) -> Tuple[List[Recipe], int]:
        query = self.db.query(Recipe).filter(
            Recipe.status == RecipeStatus.PUBLISHED
        )
        
        if category:
            query = query.filter(Recipe.category == category)
        
        if cuisine_type:
            query = query.filter(Recipe.cuisine_type == cuisine_type)
        
        if difficulty:
            query = query.filter(Recipe.difficulty == difficulty)
        
        total = query.count()
        recipes = query.order_by(
            Recipe.is_featured.desc(),
            Recipe.rating.desc(),
            Recipe.use_count.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return recipes, total

    def create_production_plan(self, plan_date: date, recipe_id: int,
                                planned_quantity: float, unit: str = None,
                                title: str = None, description: str = None,
                                start_time: datetime = None, end_time: datetime = None,
                                expected_yield: float = None, creator_id: int = None,
                                chef_in_charge_id: int = None) -> ProductionPlan:
        recipe = self.db.query(Recipe).filter(Recipe.id == recipe_id).first()
        if not recipe:
            raise ValueError("菜谱不存在")
        
        if recipe.status not in [RecipeStatus.APPROVED, RecipeStatus.PUBLISHED]:
            raise ValueError("菜谱必须先通过审核才能用于生产计划")
        
        plan = ProductionPlan(
            plan_no=generate_order_no("PP"),
            plan_date=plan_date,
            recipe_id=recipe_id,
            title=title or f"{recipe.name} - 生产计划",
            description=description,
            status=ProductionPlanStatus.DRAFT,
            planned_quantity=planned_quantity,
            unit=unit or "份",
            start_time=start_time,
            end_time=end_time,
            expected_yield=expected_yield,
            creator_id=creator_id,
            chef_in_charge_id=chef_in_charge_id
        )
        
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan

    def add_production_task(self, plan_id: int, task_name: str,
                              description: str = None, sort_order: int = 0,
                              estimated_duration_minutes: int = None,
                              assigned_to_id: int = None, dependencies: str = None,
                              equipment_needed: str = None, safety_notes: str = None) -> ProductionTask:
        plan = self.db.query(ProductionPlan).filter(
            ProductionPlan.id == plan_id
        ).first()
        if not plan:
            raise ValueError("生产计划不存在")
        
        if plan.status != ProductionPlanStatus.DRAFT:
            raise ValueError("只能修改草稿状态的生产计划")
        
        task = ProductionTask(
            plan_id=plan_id,
            task_name=task_name,
            description=description,
            status=ProductionTaskStatus.PENDING,
            assigned_to_id=assigned_to_id,
            sort_order=sort_order,
            estimated_duration_minutes=estimated_duration_minutes,
            dependencies=dependencies,
            equipment_needed=equipment_needed,
            safety_notes=safety_notes
        )
        
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def submit_production_plan(self, plan_id: int) -> Tuple[bool, str]:
        plan = self.db.query(ProductionPlan).filter(
            ProductionPlan.id == plan_id
        ).first()
        
        if not plan:
            return False, "生产计划不存在"
        
        if plan.status != ProductionPlanStatus.DRAFT:
            return False, f"生产计划状态为 {plan.status.value}，不能提交"
        
        plan.status = ProductionPlanStatus.SUBMITTED
        plan.updated_at = datetime.now()
        
        self.db.commit()
        return True, "生产计划已提交"

    def approve_production_plan(self, plan_id: int, approved_by_id: int = None) -> Tuple[bool, str]:
        plan = self.db.query(ProductionPlan).filter(
            ProductionPlan.id == plan_id
        ).first()
        
        if not plan:
            return False, "生产计划不存在"
        
        if plan.status != ProductionPlanStatus.SUBMITTED:
            return False, f"生产计划状态为 {plan.status.value}，不能审批"
        
        plan.status = ProductionPlanStatus.APPROVED
        plan.approved_by_id = approved_by_id
        plan.approved_at = datetime.now()
        plan.updated_at = datetime.now()
        
        self.db.commit()
        return True, "生产计划已批准"

    def start_production(self, plan_id: int) -> Tuple[bool, str]:
        plan = self.db.query(ProductionPlan).filter(
            ProductionPlan.id == plan_id
        ).first()
        
        if not plan:
            return False, "生产计划不存在"
        
        if plan.status != ProductionPlanStatus.APPROVED:
            return False, f"生产计划状态为 {plan.status.value}，不能开始生产"
        
        recipe = plan.recipe
        if recipe and recipe.ingredients:
            for ri in recipe.ingredients:
                inventory = self.db.query(Inventory).filter(
                    Inventory.ingredient_id == ri.ingredient_id
                ).first()
                
                if not inventory or float(inventory.quantity) < float(ri.quantity):
                    ingredient = ri.ingredient
                    return False, f"食材 {ingredient.name} 库存不足，需要 {ri.quantity}，当前 {inventory.quantity if inventory else 0}"
        
        plan.status = ProductionPlanStatus.IN_PROGRESS
        plan.actual_start_time = datetime.now()
        plan.updated_at = datetime.now()
        
        tasks = self.db.query(ProductionTask).filter(
            ProductionTask.plan_id == plan_id
        ).all()
        
        for task in tasks:
            if task.status == ProductionTaskStatus.PENDING:
                task.status = ProductionTaskStatus.IN_PROGRESS
                task.start_time = datetime.now()
        
        self.db.commit()
        return True, "生产已开始"

    def complete_production_task(self, task_id: int, notes: str = None) -> Tuple[bool, str]:
        task = self.db.query(ProductionTask).filter(
            ProductionTask.id == task_id
        ).first()
        
        if not task:
            return False, "生产任务不存在"
        
        if task.status != ProductionTaskStatus.IN_PROGRESS:
            return False, f"任务状态为 {task.status.value}，不能完成"
        
        task.status = ProductionTaskStatus.COMPLETED
        task.end_time = datetime.now()
        if task.start_time:
            task.actual_duration_minutes = int(
                (task.end_time - task.start_time).total_seconds() / 60
            )
        
        self.db.commit()
        
        plan = self.db.query(ProductionPlan).filter(
            ProductionPlan.id == task.plan_id
        ).first()
        
        if plan:
            remaining_tasks = self.db.query(ProductionTask).filter(
                ProductionTask.plan_id == task.plan_id,
                ProductionTask.status.in_([
                    ProductionTaskStatus.PENDING,
                    ProductionTaskStatus.IN_PROGRESS
                ])
            ).count()
            
            if remaining_tasks == 0:
                plan.status = ProductionPlanStatus.COMPLETED
                plan.actual_end_time = datetime.now()
                plan.actual_yield = plan.expected_yield or plan.planned_quantity
                
                recipe = plan.recipe
                if recipe:
                    recipe.use_count = (recipe.use_count or 0) + 1
                
                self.db.commit()
        
        return True, "生产任务已完成"

    def create_production_record(self, plan_id: int, action: str,
                                  operator_id: int = None, details: str = None,
                                  temperature: float = None, ph_value: float = None,
                                  batch_no: str = None, quality_check_result: str = None,
                                  quality_check_notes: str = None,
                                  notes: str = None) -> ProductionRecord:
        plan = self.db.query(ProductionPlan).filter(
            ProductionPlan.id == plan_id
        ).first()
        
        if not plan:
            raise ValueError("生产计划不存在")
        
        record = ProductionRecord(
            plan_id=plan_id,
            record_date=datetime.now(),
            operator_id=operator_id,
            action=action,
            details=details,
            temperature=temperature,
            ph_value=ph_value,
            batch_no=batch_no,
            quality_check_result=quality_check_result,
            quality_check_notes=quality_check_notes,
            notes=notes
        )
        
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get_production_plans(self, status: ProductionPlanStatus = None,
                              recipe_id: int = None, chef_in_charge_id: int = None,
                              start_date: date = None, end_date: date = None,
                              page: int = 1, page_size: int = 20) -> Tuple[List[ProductionPlan], int]:
        query = self.db.query(ProductionPlan)
        
        if status:
            query = query.filter(ProductionPlan.status == status)
        
        if recipe_id:
            query = query.filter(ProductionPlan.recipe_id == recipe_id)
        
        if chef_in_charge_id:
            query = query.filter(ProductionPlan.chef_in_charge_id == chef_in_charge_id)
        
        if start_date:
            query = query.filter(ProductionPlan.plan_date >= start_date)
        
        if end_date:
            query = query.filter(ProductionPlan.plan_date <= end_date)
        
        total = query.count()
        plans = query.order_by(
            ProductionPlan.plan_date.desc(),
            ProductionPlan.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return plans, total

    def get_chef_recipes(self, creator_id: int, status: RecipeStatus = None) -> List[Recipe]:
        query = self.db.query(Recipe).filter(Recipe.creator_id == creator_id)
        
        if status:
            query = query.filter(Recipe.status == status)
        
        return query.order_by(Recipe.created_at.desc()).all()
