from .flru import FLCollector
from .kwork import KworkCollector
from .upwork import UpworkCollector
from .freelance_ru import FreelanceRuCollector
from .workzilla import WorkzillaCollector
from .weblancer import WeblancerCollector
from .freelancer import FreelancerCollector
from .toptal import ToptalCollector
from .design99 import Design99Collector

ALL_COLLECTORS = [
    FLCollector(), KworkCollector(), UpworkCollector(),
    FreelanceRuCollector(), WorkzillaCollector(), WeblancerCollector(),
    FreelancerCollector(), ToptalCollector(), Design99Collector(),
]
