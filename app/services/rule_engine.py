from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, time
import re

from app.models import PlaylistRule


class RuleEngine:
    """Engine for evaluating and applying playlist rules"""

    def __init__(self):
        self.rule_evaluators = {
            'block': self._evaluate_blocking_rule,
            'prefer': self._evaluate_preference_rule,
            'require': self._evaluate_requirement_rule
        }

    def evaluate_item_against_rules(self, item_data: Dict[str, Any],
                                   rules: List[PlaylistRule],
                                   context: Optional[Dict[str, Any]] = None) -> Tuple[bool, List[str]]:
        """
        Evaluate if an item passes all rules
        Returns: (is_allowed, reasons)
        """
        reasons = []
        is_allowed = True

        # Get applicable rules for current time
        applicable_rules = self._filter_applicable_rules(rules)

        # Sort by priority (highest first)
        applicable_rules.sort(key=lambda r: r.priority, reverse=True)

        # Evaluate each rule
        for rule in applicable_rules:
            evaluator = self.rule_evaluators.get(rule.rule_type)
            if not evaluator:
                continue

            passes, reason = evaluator(item_data, rule, context)

            if rule.rule_type == 'block' and not passes:
                is_allowed = False
                reasons.append(f"BLOCKED: {reason}")

            elif rule.rule_type == 'require' and not passes:
                is_allowed = False
                reasons.append(f"REQUIRED: {reason}")

            elif rule.rule_type == 'prefer':
                if passes:
                    reasons.append(f"PREFERRED: {reason}")
                # Preferences don't block items, just influence scoring

        return is_allowed, reasons

    def score_item_with_rules(self, item_data: Dict[str, Any],
                             rules: List[PlaylistRule],
                             context: Optional[Dict[str, Any]] = None) -> float:
        """
        Score an item based on preference rules (0-100)
        Higher scores = better matches
        """
        base_score = 50.0  # Neutral score
        applicable_rules = self._filter_applicable_rules(rules)

        for rule in applicable_rules:
            if rule.rule_type == 'prefer':
                passes, _ = self._evaluate_preference_rule(item_data, rule, context)
                if passes:
                    # Add weighted score based on priority
                    weight = rule.priority / 100.0  # Convert priority to 0-1 weight
                    base_score += 20 * weight  # Up to 20 points per preference

            elif rule.rule_type == 'require':
                passes, _ = self._evaluate_requirement_rule(item_data, rule, context)
                if passes:
                    base_score += 10  # Bonus for meeting requirements

        return min(100.0, max(0.0, base_score))  # Clamp to 0-100

    def _filter_applicable_rules(self, rules: List[PlaylistRule],
                                check_time: Optional[datetime] = None) -> List[PlaylistRule]:
        """Filter rules that apply to current time/day"""
        if check_time is None:
            check_time = datetime.now()

        applicable = []
        for rule in rules:
            if rule.status == 'active' and rule.applies_to_time(check_time.time(), check_time.strftime('%a')):
                applicable.append(rule)

        return applicable

    def _evaluate_blocking_rule(self, item_data: Dict[str, Any],
                               rule: PlaylistRule,
                               context: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
        """Evaluate a blocking rule - returns (passes, reason)"""
        criteria = rule.criteria.lower()

        # Extract item attributes for matching
        title = item_data.get('title', '').lower()
        artist = item_data.get('artist', '').lower()
        genre = item_data.get('genre', '').lower()
        metadata = item_data.get('metadata', {})

        # Common blocking patterns
        if 'explicit' in criteria and 'no explicit' in criteria.replace('_', ' '):
            is_explicit = metadata.get('explicit', False) or metadata.get('parental_advisory', False)
            return not is_explicit, f"explicit content ({'found' if is_explicit else 'not found'})"

        if 'country' in criteria and 'no country' in criteria.replace('_', ' '):
            is_country = 'country' in genre or 'country' in title or 'country' in artist
            return not is_country, f"country music ({'found' if is_country else 'not found'})"

        if 'heavy metal' in criteria and 'no heavy metal' in criteria:
            is_metal = any(metal_word in genre for metal_word in ['metal', 'death', 'black', 'doom'])
            return not is_metal, f"heavy metal ({'found' if is_metal else 'not found'})"

        # Generic keyword blocking
        blocked_keywords = self._extract_keywords_from_criteria(criteria, 'block')
        for keyword in blocked_keywords:
            if keyword in title or keyword in artist or keyword in genre:
                return False, f"contains blocked keyword '{keyword}'"

        return True, "no blocking criteria matched"

    def _evaluate_preference_rule(self, item_data: Dict[str, Any],
                                 rule: PlaylistRule,
                                 context: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
        """Evaluate a preference rule - returns (matches, reason)"""
        criteria = rule.criteria.lower()

        title = item_data.get('title', '').lower()
        artist = item_data.get('artist', '').lower()
        genre = item_data.get('genre', '').lower()
        mood = item_data.get('mood', '').lower()

        # Genre preferences
        if 'pop' in criteria and 'pop' in genre:
            return True, "matches pop music preference"

        if 'jazz' in criteria and 'jazz' in genre:
            return True, "matches jazz music preference"

        if 'rock' in criteria and 'rock' in genre:
            return True, "matches rock music preference"

        if 'classical' in criteria and 'classical' in genre:
            return True, "matches classical music preference"

        # Mood preferences
        if 'upbeat' in criteria and mood in ['energizing', 'upbeat', 'bright']:
            return True, "matches upbeat mood preference"

        if 'relaxing' in criteria and mood in ['mellow', 'cozy', 'peaceful']:
            return True, "matches relaxing mood preference"

        # Time-based preferences
        if context:
            time_period = context.get('time_context', {}).get('period', '')

            if 'morning' in criteria and 'morning' in time_period:
                return True, "matches morning time preference"

            if 'evening' in criteria and 'evening' in time_period:
                return True, "matches evening time preference"

        # Generic keyword matching
        preferred_keywords = self._extract_keywords_from_criteria(criteria, 'prefer')
        for keyword in preferred_keywords:
            if keyword in title or keyword in artist or keyword in genre:
                return True, f"matches preferred keyword '{keyword}'"

        return False, "no preference criteria matched"

    def _evaluate_requirement_rule(self, item_data: Dict[str, Any],
                                  rule: PlaylistRule,
                                  context: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
        """Evaluate a requirement rule - returns (meets_requirement, reason)"""
        criteria = rule.criteria.lower()

        title = item_data.get('title', '').lower()
        artist = item_data.get('artist', '').lower()
        genre = item_data.get('genre', '').lower()
        duration = item_data.get('duration_seconds', 0)

        # Duration requirements
        if 'under' in criteria and 'minutes' in criteria:
            # Extract duration requirement (e.g., "under 4 minutes")
            match = re.search(r'under (\d+) minutes?', criteria)
            if match:
                max_minutes = int(match.group(1))
                max_seconds = max_minutes * 60
                meets_req = duration <= max_seconds
                return meets_req, f"duration {'meets' if meets_req else 'exceeds'} {max_minutes}min requirement ({duration}s)"

        if 'over' in criteria and 'minutes' in criteria:
            # Extract duration requirement (e.g., "over 2 minutes")
            match = re.search(r'over (\d+) minutes?', criteria)
            if match:
                min_minutes = int(match.group(1))
                min_seconds = min_minutes * 60
                meets_req = duration >= min_seconds
                return meets_req, f"duration {'meets' if meets_req else 'below'} {min_minutes}min requirement ({duration}s)"

        # Genre requirements
        if 'must be' in criteria:
            required_genre = criteria.replace('must be', '').strip()
            meets_req = required_genre in genre
            return meets_req, f"{'meets' if meets_req else 'fails'} required genre '{required_genre}'"

        # Quality requirements
        if 'high quality' in criteria:
            quality = item_data.get('metadata', {}).get('quality', 'standard')
            meets_req = quality in ['high', 'lossless', 'hd']
            return meets_req, f"{'meets' if meets_req else 'fails'} high quality requirement"

        return True, "no specific requirements to check"

    def _extract_keywords_from_criteria(self, criteria: str, rule_type: str) -> List[str]:
        """Extract keywords from rule criteria"""
        keywords = []

        # Remove common rule prefixes
        criteria = criteria.replace('don\'t play', '').replace('no ', '').replace('prefer ', '').replace('require ', '')

        # Split by common separators
        potential_keywords = re.split(r'[,;|]', criteria)

        for keyword in potential_keywords:
            keyword = keyword.strip()
            if len(keyword) > 2:  # Only meaningful keywords
                keywords.append(keyword)

        return keywords

    def create_sample_rules(self, playlist_id: Optional[int] = None) -> List[PlaylistRule]:
        """Create some sample rules for testing"""
        rules = []

        # Global blocking rule
        rules.append(PlaylistRule.create_global_rule(
            name="Block Explicit Content Morning",
            criteria="don't play explicit lyrics",
            rule_type="block",
            start_time="06:00",
            end_time="10:00",
            priority=90,
            description="Block explicit content during morning hours"
        ))

        # Genre preference
        rules.append(PlaylistRule.create_global_rule(
            name="Prefer Pop Music",
            criteria="prefer pop music",
            rule_type="prefer",
            priority=60,
            description="General preference for pop music"
        ))

        # Time-based preference
        rules.append(PlaylistRule.create_global_rule(
            name="Upbeat Morning Music",
            criteria="prefer upbeat energizing music",
            rule_type="prefer",
            start_time="07:00",
            end_time="09:00",
            day_of_week="Mon,Tue,Wed,Thu,Fri",
            priority=80,
            description="Energizing music for weekday mornings"
        ))

        # Duration requirement
        rules.append(PlaylistRule.create_global_rule(
            name="Standard Track Length",
            criteria="under 6 minutes",
            rule_type="require",
            priority=70,
            description="Keep tracks under 6 minutes for radio format"
        ))

        if playlist_id:
            # Playlist-specific rule example
            rules.append(PlaylistRule.create_playlist_rule(
                playlist_id=playlist_id,
                name="Evening Jazz Preference",
                criteria="prefer jazz and blues",
                rule_type="prefer",
                start_time="18:00",
                end_time="22:00",
                priority=85,
                description="Jazz preference for evening playlist"
            ))

        return rules

    def validate_rule_criteria(self, criteria: str, rule_type: str) -> Tuple[bool, str]:
        """Validate rule criteria syntax"""
        if not criteria or not criteria.strip():
            return False, "Criteria cannot be empty"

        criteria_lower = criteria.lower()

        # Check for conflicting criteria
        if rule_type == 'block' and any(word in criteria_lower for word in ['prefer', 'require']):
            return False, "Block rules should not contain preference language"

        if rule_type == 'prefer' and any(word in criteria_lower for word in ['don\'t', 'no ', 'block']):
            return False, "Preference rules should not contain blocking language"

        # Check for reasonable length
        if len(criteria) > 500:
            return False, "Criteria too long (max 500 characters)"

        return True, "Valid criteria"