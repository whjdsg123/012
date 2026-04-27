from typing import List, Optional, Tuple, Dict
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func
from models.production import Recipe, RecipeStatus, RecipeIngredient, DifficultyLevel
from models.recipe_review import (
    RecipeReview, ReviewStatus, RecipeSimilarity
)
from models.user import User, UserType
from models.notification import Notification, NotificationType
from datetime import datetime, timedelta
import difflib
from collections import Counter
import logging

logger = logging.getLogger(__name__)


class RecipeReviewService:
    def __init__(self, db: Session):
        self.db = db

    def submit_recipe_for_review(self, recipe_id: int) -> Tuple[bool, str, List[dict]]:
        recipe = self.db.query(Recipe).filter(Recipe.id == recipe_id).first()
        
        if not recipe:
            return False, "菜谱不存在", []
        
        if recipe.status not in [RecipeStatus.DRAFT, RecipeStatus.REJECTED]:
            return False, "菜谱当前状态不可提交审核", []
        
        similar_recipes = self._check_duplicates(recipe)
        
        recipe.status = RecipeStatus.PENDING_REVIEW
        recipe.updated_at = datetime.now()
        
        self.db.commit()
        self.db.refresh(recipe)
        
        return True, "菜谱已提交审核", similar_recipes

    def _check_duplicates(self, recipe: Recipe) -> List[dict]:
        all_recipes = self.db.query(Recipe).filter(
            Recipe.id != recipe.id,
            Recipe.status.in_([RecipeStatus.APPROVED, RecipeStatus.PUBLISHED])
        ).all()
        
        similar_recipes = []
        
        for other in all_recipes:
            similarity_score = self._calculate_similarity(recipe, other)
            
            if similarity_score >= 0.7:
                similar_recipes.append({
                    'recipe_id': other.id,
                    'name': other.name,
                    'similarity_score': similarity_score,
                    'status': other.status.value
                })
                
                similarity = RecipeSimilarity(
                    recipe_id=recipe.id,
                    similar_recipe_id=other.id,
                    similarity_score=similarity_score,
                    name_similarity=self._name_similarity(recipe.name, other.name),
                    ingredients_similarity=self._ingredients_similarity(recipe, other),
                    instructions_similarity=self._instructions_similarity(recipe, other),
                    category_similarity=1.0 if recipe.category == other.category else 0.0,
                    is_duplicate_candidate=similarity_score >= 0.85
                )
                self.db.add(similarity)
        
        self.db.commit()
        
        return sorted(similar_recipes, key=lambda x: x['similarity_score'], reverse=True)

    def _calculate_similarity(self, recipe1: Recipe, recipe2: Recipe) -> float:
        name_sim = self._name_similarity(recipe1.name, recipe2.name)
        ing_sim = self._ingredients_similarity(recipe1, recipe2)
        instr_sim = self._instructions_similarity(recipe1, recipe2)
        cat_sim = 1.0 if recipe1.category == recipe2.category else 0.0
        
        weights = {
            'name': 0.3,
            'ingredients': 0.4,
            'instructions': 0.2,
            'category': 0.1
        }
        
        total = (
            name_sim * weights['name'] +
            ing_sim * weights['ingredients'] +
            instr_sim * weights['instructions'] +
            cat_sim * weights['category']
        )
        
        return round(total, 4)

    def _name_similarity(self, name1: str, name2: str) -> float:
        if not name1 or not name2:
            return 0.0
        return difflib.SequenceMatcher(None, name1.lower(), name2.lower()).ratio()

    def _ingredients_similarity(self, recipe1: Recipe, recipe2: Recipe) -> float:
        ings1 = [ri.ingredient_id for ri in recipe1.ingredients] if recipe1.ingredients else []
        ings2 = [ri.ingredient_id for ri in recipe2.ingredients] if recipe2.ingredients else []
        
        if not ings1 and not ings2:
            return 0.5
        if not ings1 or not ings2:
            return 0.0
        
        set1 = set(ings1)
        set2 = set(ings2)
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        return intersection / union if union > 0 else 0.0

    def _instructions_similarity(self, recipe1: Recipe, recipe2: Recipe) -> float:
        instr1 = recipe1.instructions or ""
        instr2 = recipe2.instructions or ""
        
        if not instr1 and not instr2:
            return 0.5
        if not instr1 or not instr2:
            return 0.0
        
        return difflib.SequenceMatcher(None, instr1.lower(), instr2.lower()).ratio()

    def get_pending_reviews(self, reviewer_id: int = None) -> List[Recipe]:
        query = self.db.query(Recipe).filter(
            Recipe.status == RecipeStatus.PENDING_REVIEW
        )
        
        if reviewer_id:
            query = query.join(RecipeReview).filter(
                RecipeReview.reviewer_id == reviewer_id
            )
        
        return query.order_by(Recipe.created_at).all()

    def create_review(self, recipe_id: int, reviewer_id: int,
                      overall_rating: int = None, taste_rating: int = None,
                      nutrition_rating: int = None, difficulty_rating: int = None,
                      presentation_rating: int = None, review_comment: str = None,
                      positives: str = None, improvements: str = None,
                      suggestions: str = None) -> RecipeReview:
        recipe = self.db.query(Recipe).filter(Recipe.id == recipe_id).first()
        if not recipe:
            raise ValueError("菜谱不存在")
        
        if recipe.status != RecipeStatus.PENDING_REVIEW:
            raise ValueError("菜谱不在审核状态")
        
        review = RecipeReview(
            recipe_id=recipe_id,
            reviewer_id=reviewer_id,
            status=ReviewStatus.IN_REVIEW,
            overall_rating=overall_rating,
            taste_rating=taste_rating,
            nutrition_rating=nutrition_rating,
            difficulty_rating=difficulty_rating,
            presentation_rating=presentation_rating,
            review_comment=review_comment,
            positives=positives,
            improvements=improvements,
            suggestions=suggestions
        )
        
        self.db.add(review)
        recipe.status = RecipeStatus.REVIEWING
        self.db.commit()
        self.db.refresh(review)
        
        return review

    def approve_recipe(self, review_id: int, approval_comment: str = None) -> Tuple[bool, str]:
        review = self.db.query(RecipeReview).filter(RecipeReview.id == review_id).first()
        
        if not review:
            return False, "审核记录不存在"
        
        if review.status == ReviewStatus.APPROVED:
            return False, "审核已完成"
        
        recipe = self.db.query(Recipe).filter(Recipe.id == review.recipe_id).first()
        if not recipe:
            return False, "菜谱不存在"
        
        review.status = ReviewStatus.APPROVED
        review.approval_decision = RecipeStatus.APPROVED
        review.approved_at = datetime.now()
        review.review_comment = approval_comment or review.review_comment
        
        recipe.status = RecipeStatus.APPROVED
        recipe.reviewed_by_id = review.reviewer_id
        recipe.reviewed_at = datetime.now()
        recipe.review_comment = approval_comment
        
        self.db.commit()
        
        return True, "菜谱审核通过"

    def reject_recipe(self, review_id: int, rejection_reason: str) -> Tuple[bool, str]:
        if not rejection_reason or len(rejection_reason.strip()) == 0:
            return False, "请提供拒绝原因"
        
        review = self.db.query(RecipeReview).filter(RecipeReview.id == review_id).first()
        
        if not review:
            return False, "审核记录不存在"
        
        recipe = self.db.query(Recipe).filter(Recipe.id == review.recipe_id).first()
        if not recipe:
            return False, "菜谱不存在"
        
        review.status = ReviewStatus.REJECTED
        review.rejection_reason = rejection_reason
        review.approval_decision = RecipeStatus.REJECTED
        
        recipe.status = RecipeStatus.REJECTED
        recipe.reviewed_by_id = review.reviewer_id
        recipe.reviewed_at = datetime.now()
        recipe.review_comment = rejection_reason
        
        self.db.commit()
        
        return True, "菜谱已拒绝"

    def request_revision(self, review_id: int, revision_required: str) -> Tuple[bool, str]:
        if not revision_required or len(revision_required.strip()) == 0:
            return False, "请提供修改要求"
        
        review = self.db.query(RecipeReview).filter(RecipeReview.id == review_id).first()
        
        if not review:
            return False, "审核记录不存在"
        
        recipe = self.db.query(Recipe).filter(Recipe.id == review.recipe_id).first()
        if not recipe:
            return False, "菜谱不存在"
        
        review.status = ReviewStatus.NEEDS_REVISION
        review.revision_required = revision_required
        
        recipe.status = RecipeStatus.DRAFT
        recipe.reviewed_by_id = review.reviewer_id
        recipe.reviewed_at = datetime.now()
        recipe.review_comment = revision_required
        
        self.db.commit()
        
        return True, "已要求修改"

    def publish_recipe(self, recipe_id: int) -> Tuple[bool, str]:
        recipe = self.db.query(Recipe).filter(Recipe.id == recipe_id).first()
        
        if not recipe:
            return False, "菜谱不存在"
        
        if recipe.status != RecipeStatus.APPROVED:
            return False, "菜谱必须先通过审核才能发布"
        
        recipe.status = RecipeStatus.PUBLISHED
        recipe.published_at = datetime.now()
        
        self.db.commit()
        self.db.refresh(recipe)
        
        self._send_recipe_publish_notification(recipe)
        
        return True, "菜谱已发布"
    
    def _send_recipe_publish_notification(self, recipe: Recipe) -> None:
        try:
            existing_notification = self.db.query(Notification).filter(
                Notification.reference_id == recipe.id,
                Notification.notification_type == NotificationType.RECIPE,
                Notification.reference_type == "recipe_publish"
            ).first()
            
            if existing_notification:
                logger.info(f"Recipe publish notification for {recipe.name} already sent")
                return
            
            title = f"新菜品上架: {recipe.name}"
            
            content_parts = [f"新菜品「{recipe.name}」已上架！"]
            if recipe.category:
                content_parts.append(f"分类: {recipe.category}")
            if recipe.cuisine_type:
                content_parts.append(f"菜系: {recipe.cuisine_type}")
            if recipe.difficulty:
                content_parts.append(f"难度: {recipe.difficulty.value}")
            if recipe.prep_time_minutes or recipe.cook_time_minutes:
                total_time = (recipe.prep_time_minutes or 0) + (recipe.cook_time_minutes or 0)
                content_parts.append(f"烹饪时间: {total_time} 分钟")
            if recipe.calories_per_serving:
                content_parts.append(f"每份热量: {recipe.calories_per_serving} kcal")
            
            content = "\n".join(content_parts)
            
            all_active_users = self.db.query(User).filter(
                User.status == 'active'
            ).all()
            
            notification_count = 0
            for user in all_active_users:
                notification = Notification(
                    user_id=user.id,
                    title=title,
                    content=content,
                    notification_type=NotificationType.RECIPE,
                    reference_id=recipe.id,
                    reference_type="recipe_publish",
                    action_url=f"/recipes/{recipe.id}",
                    action_text="查看详情",
                    priority=0
                )
                self.db.add(notification)
                notification_count += 1
            
            self.db.commit()
            logger.info(f"Recipe publish notification sent to {notification_count} users for recipe: {recipe.name}")
            
        except Exception as e:
            logger.error(f"Error sending recipe publish notification: {e}", exc_info=True)
            self.db.rollback()

    def get_recipe_reviews(self, recipe_id: int) -> List[RecipeReview]:
        return self.db.query(RecipeReview).filter(
            RecipeReview.recipe_id == recipe_id
        ).order_by(RecipeReview.created_at.desc()).all()

    def get_user_recipes(self, creator_id: int, status: RecipeStatus = None) -> List[Recipe]:
        query = self.db.query(Recipe).filter(Recipe.creator_id == creator_id)
        
        if status:
            query = query.filter(Recipe.status == status)
        
        return query.order_by(Recipe.created_at.desc()).all()

    def search_recipes(self, keyword: str = None, category: str = None,
                        cuisine_type: str = None, status: RecipeStatus = None,
                        difficulty: DifficultyLevel = None, creator_id: int = None,
                        is_approved: bool = None, page: int = 1,
                        page_size: int = 20) -> Tuple[List[Recipe], int]:
        query = self.db.query(Recipe)
        
        if keyword:
            query = query.filter(
                or_(
                    Recipe.name.contains(keyword),
                    Recipe.description.contains(keyword),
                    Recipe.code.contains(keyword)
                )
            )
        
        if category:
            query = query.filter(Recipe.category == category)
        
        if cuisine_type:
            query = query.filter(Recipe.cuisine_type == cuisine_type)
        
        if status:
            query = query.filter(Recipe.status == status)
        
        if difficulty:
            query = query.filter(Recipe.difficulty == difficulty)
        
        if creator_id:
            query = query.filter(Recipe.creator_id == creator_id)
        
        if is_approved is not None:
            if is_approved:
                query = query.filter(Recipe.status.in_([RecipeStatus.APPROVED, RecipeStatus.PUBLISHED]))
            else:
                query = query.filter(Recipe.status.notin_([RecipeStatus.APPROVED, RecipeStatus.PUBLISHED]))
        
        total = query.count()
        recipes = query.order_by(Recipe.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return recipes, total

    def get_similar_recipes(self, recipe_id: int, threshold: float = 0.7) -> List[dict]:
        similarities = self.db.query(RecipeSimilarity).filter(
            or_(
                RecipeSimilarity.recipe_id == recipe_id,
                RecipeSimilarity.similar_recipe_id == recipe_id
            ),
            RecipeSimilarity.similarity_score >= threshold
        ).order_by(RecipeSimilarity.similarity_score.desc()).all()
        
        result = []
        for sim in similarities:
            other_id = sim.similar_recipe_id if sim.recipe_id == recipe_id else sim.recipe_id
            other = self.db.query(Recipe).filter(Recipe.id == other_id).first()
            
            if other:
                result.append({
                    'recipe_id': other_id,
                    'name': other.name,
                    'code': other.code,
                    'status': other.status.value,
                    'similarity_score': sim.similarity_score,
                    'is_verified_duplicate': sim.is_verified_duplicate
                })
        
        return result

    def mark_as_duplicate(self, similarity_id: int, is_duplicate: bool = True,
                          checked_by_id: int = None) -> Tuple[bool, str]:
        similarity = self.db.query(RecipeSimilarity).filter(
            RecipeSimilarity.id == similarity_id
        ).first()
        
        if not similarity:
            return False, "相似度记录不存在"
        
        similarity.is_verified_duplicate = is_duplicate
        similarity.checked_by_id = checked_by_id
        similarity.checked_at = datetime.now()
        
        self.db.commit()
        
        return True, f"已标记为{'重复' if is_duplicate else '非重复'}"
