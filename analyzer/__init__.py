"""AI Codebase Investigator static repository intelligence package."""

from .engine import Analyzer
from .features import extract_features
from .ml_dataset import build_historical_dataset, dataset_from_features
from .ml_model import BaselineRiskModel
from .intelligence import analyze_intelligence, impact_analysis
from .comparison import compare_analysis_results, compare_files, compare_snapshots, create_snapshot
from .investigation import investigate_file
from .repository import Repository
from .risk import analyze_risk

__all__ = [
	"Analyzer",
	"BaselineRiskModel",
	"Repository",
	"analyze_risk",
	"build_historical_dataset",
	"dataset_from_features",
	"extract_features",
	"analyze_intelligence",
	"impact_analysis",
	"compare_analysis_results",
	"compare_files",
	"compare_snapshots",
	"create_snapshot",
	"investigate_file",
]
