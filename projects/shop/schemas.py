from pydantic import BaseModel
from typing import List

# 1. تطابق الـ Compatibility Breakdown في الفرونت إند
class CompatibilityScores(BaseModel):
    silhouetteMatch: int
    colorHarmony: int
    proportionBalance: int

# 2. تطابق بنية الألوان في الـ recommendedColors في الفرونت إند
class RecommendedColor(BaseModel):
    name: str
    hex: str

# 3. الهيكل الرئيسي الذي يغذي resultData بالكامل
class AnalysisResult(BaseModel):
    bodyType: str
    undertone: str
    fitScore: int
    garmentName: str
    # الحقول التالية تطابق تماماً ما استخدمتِه في كود الـ React
    recommendedColors: List[RecommendedColor]
    bodyTips: List[str]
    compatibilityScores: CompatibilityScores