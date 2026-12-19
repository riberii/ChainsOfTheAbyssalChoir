"""Abyssal Choir Inquisition: high-level sociological paradoxes, ethical dilemmas & psychological-horror lessons for the Fallen Angel."""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Final, Optional

from systems.qte_system import QTE


@dataclass(frozen=True)
class InquisitionQuestion:
    key: str
    category: str       # "SOCIOLOGICAL PARADOX" | "MORAL DILEMMA" | "PSYCHOLOGICAL LESSON"
    title: str
    difficulty: int     # 1..3
    prompt: str
    choices: tuple[str, str, str, str]
    correct_idx: int
    explanation: str


QUESTION_BANK: Final[tuple[InquisitionQuestion, ...]] = (
    # ---------------- SOCIOLOGICAL PARADOXES ----------------
    InquisitionQuestion(
        key="goodharts_altar",
        category="SOCIOLOGICAL PARADOX",
        title="Goodhart's Altar",
        difficulty=2,
        prompt="The Choir measures purity only by prayers recited per hour. Soon novices whisper hollow syllables faster until zero devotion remains. What law explains this collapse?",
        choices=(
            "Once a proxy measure becomes a target, it ceases to be a valid measure.",
            "Strict surveillance always raises intrinsic sincerity over time.",
            "Sacred rituals decay strictly from lack of external punishment.",
            "Competition among believers multiplies genuine moral feeling.",
        ),
        correct_idx=0,
        explanation="Goodhart's Law: optimizing a metric destroys its correlation with the true virtue it tracked.",
    ),
    InquisitionQuestion(
        key="abilene_vigil",
        category="SOCIOLOGICAL PARADOX",
        title="The Abilene Vigil",
        difficulty=2,
        prompt="Every penitent secretly dreads the midnight penance march, yet each votes 'Yes' out of fear of appearing weak—so all suffer what none desired. What drives this?",
        choices=(
            "Collective ignorance solved only by harsher unanimity.",
            "Pluralistic ignorance mistaking compliance for group consensus.",
            "A rational Nash equilibrium maximizing individual utility.",
            "Spontaneous moral conversion triggered by shared fatigue.",
        ),
        correct_idx=1,
        explanation="The Abilene Paradox arises from pluralistic ignorance: each conforms to a phantom consensus nobody wants.",
    ),
    InquisitionQuestion(
        key="panopticon_halo",
        category="SOCIOLOGICAL PARADOX",
        title="The Blind Panopticon",
        difficulty=2,
        prompt="The Warden removes the jailer from the central tower, yet inmates keep policing themselves in dread that an eye might be watching right now. Why do the chains tighten themselves?",
        choices=(
            "Internalized possibility of observation turns the watched into their own warden.",
            "Invisible guards exert greater physical force than visible ones.",
            "Habitual terror disappears immediately once certainty vanishes.",
            "External authority can never function without constant violence.",
        ),
        correct_idx=0,
        explanation="Bentham/Foucault's Panopticon: unverifiable surveillance breeds self-policing obedience inside the subject's own mind.",
    ),
    InquisitionQuestion(
        key="braess_sanctum",
        category="SOCIOLOGICAL PARADOX",
        title="Braess's Sanctuary",
        difficulty=3,
        prompt="To ease pilgrim deaths across two narrow bridges, the Cathedral opens a wide shortcut linking them. Selfish travelers rush the shortcut—and fatalities double. Why?",
        choices=(
            "Individual route optimization degrades total equilibrium when routes share bottlenecks.",
            "Pilgrims intentionally seek slower paths out of ascetic pride.",
            "Adding capacity to any network always reduces average transit time.",
            "Central congestion occurs only when total pilgrim numbers increase.",
        ),
        correct_idx=0,
        explanation="Braess's Paradox: egoistic equilibrium shifts users onto shared bottlenecks, making everyone strictly worse off.",
    ),
    InquisitionQuestion(
        key="tocqueville_grace",
        category="SOCIOLOGICAL PARADOX",
        title="Tocqueville's Revolt",
        difficulty=2,
        prompt="Under centuries of total starvation, the flock stayed docile. Only after the Choir eased half their tithes did furious rebellion erupt. Why?",
        choices=(
            "Mercy proves weakness and lowers every expectation to zero.",
            "Rising concessions unlock hope, turning tolerable fate into felt injustice.",
            "Oppression causes rebellion strictly at the moment of peak misery.",
            "Revolts stem purely from physiological strength after meals.",
        ),
        correct_idx=1,
        explanation="The Tocqueville Effect: partial reform makes grievance feel contingent and remediable rather than inevitable.",
    ),
    InquisitionQuestion(
        key="girard_scapegoat",
        category="SOCIOLOGICAL PARADOX",
        title="The Mimetic Vessel",
        difficulty=3,
        prompt="Rivalries tear the Choir apart until every faction unites by projecting all sin onto a single chained Seraph. Peace returns—yet only until tension rebuilds. What breaks this cycle?",
        choices=(
            "Sacrificing a slightly guiltier victim at each solstice.",
            "Refusing unanimity and unmasking the scapegoat's innocence.",
            "Escalating mimetic rivalry so both sides match weapon strength.",
            "Concealing the sacrifice behind blindfolds so no witness remembers.",
        ),
        correct_idx=1,
        explanation="René Girard: the scapegoat mechanism restores peace only while the mob believes the victim is truly to blame.",
    ),
    InquisitionQuestion(
        key="durkheim_anomie",
        category="SOCIOLOGICAL PARADOX",
        title="Feast of Anomie",
        difficulty=2,
        prompt="A fallen noble inherits limitless gold overnight, freed from every rule and limit—yet falls into despair and self-harm faster than when destitute. What afflicts him?",
        choices=(
            "Normlessness (anomie) where unbounded desire outruns all possible meaning.",
            "Material poverty returning silently through inflation.",
            "Strict ascetic dogma forcing surplus wealth into charity.",
            "Biochemical immunity against excess dopamine.",
        ),
        correct_idx=0,
        explanation="Durkheim's Anomie: when social norms and finite horizons collapse, limitless aspiration turns into futile torment.",
    ),
    InquisitionQuestion(
        key="chesterton_chain",
        category="SOCIOLOGICAL PARADOX",
        title="The Unexamined Seal",
        difficulty=2,
        prompt="An initiate finds an ancient rune seal across a crypt door and smashes it immediately because its purpose looks absurd. Which discipline warns against this?",
        choices=(
            "Understand why a barrier was erected before dismantling what may hold back an abyss.",
            "Every ancient restriction is merely superstition masking tyrant fear.",
            "Destroying old institutions before testing guarantees swift progress.",
            "If a rule's reason is forgotten, its original danger must already be dead.",
        ),
        correct_idx=0,
        explanation="Chesterton's Fence: never tear down an institutional constraint until you grasp the threat it evolved to contain.",
    ),
    # ---------------- MORAL & ETHICAL DILEMMAS ----------------
    InquisitionQuestion(
        key="newcomb_choir",
        category="MORAL DILEMMA",
        title="Newcomb's Oracle",
        difficulty=3,
        prompt="An infallible Choir prophet filled Chest B with 1,000 Souls ONLY if it foresaw you taking Chest B alone; if you take both A (+1 Soul) and B, B is already empty. Two-boxers argue B is now fixed; one-boxers trust the prophet's history. What exposes the tension?",
        choices=(
            "Dominance reasoning vs. evidential correlation with an accurate predictor.",
            "True randomness eliminating any distinction between A and B.",
            "Moral luck removing agency once a chest is locked.",
            "Deontological duty requiring both chests to remain unopened.",
        ),
        correct_idx=0,
        explanation="Newcomb's Paradox pits causal dominance (taking both nets +1) against evidential decision theory (one-boxers leave rich).",
    ),
    InquisitionQuestion(
        key="omelas_covenant",
        category="MORAL DILEMMA",
        title="The Cellar of Omelas",
        difficulty=2,
        prompt="A gleaming city of ecstatic bliss depends magically on one innocent child starving forever in a basement; freeing the child collapses the city's joy instantly. Which critique condemns staying?",
        choices=(
            "Aggregate happiness cannot justify using an unconsenting victim solely as means.",
            "A suffering child technically reduces the city's mean by less than 0.01%.",
            "True bliss requires two children so burden is evenly shared.",
            "Compassion harms the child by removing their cosmic significance.",
        ),
        correct_idx=0,
        explanation="Le Guin's Omelas tests pure utilitarianism against Kantian dignity and the moral horror of purchased utopia.",
    ),
    InquisitionQuestion(
        key="repugnant_halo",
        category="MORAL DILEMMA",
        title="Parfit's Choir",
        difficulty=3,
        prompt="Total utilitarianism ranks a realm of 10 trillion barely-endurable lives—waking only in dull gray ache—higher than 10 million radiant, joyful angels, because summed utility is larger. What is this?",
        choices=(
            "The Repugnant Conclusion exposing pure additive population ethics.",
            "Hare's golden rule resolving scarcity by shrinking life quality.",
            "Rawlsian maximin proving the worst-off always win in large crowds.",
            "Moral nihilism denying that joyful lives carry positive weight.",
        ),
        correct_idx=0,
        explanation="Derek Parfit's Repugnant Conclusion shows naive totalism trades ecstatic lives for vast quantities of near-zero existence.",
    ),
    InquisitionQuestion(
        key="dirty_hands_walzer",
        category="MORAL DILEMMA",
        title="The Warden's Dirty Hands",
        difficulty=2,
        prompt="You must torture one captured cultist right now to disarm a plague bomb in a packed nave. Even if doing it saves thousands, why does Michael Walzer say you become guilty?",
        choices=(
            "Right action under supreme emergency can remain a genuine moral crime leaving guilt.",
            "A good consequence retroactively erases the wrongness of the torture completely.",
            "Refusing to act preserves clean hands at zero moral cost to the refugees.",
            "Only intentions, never outcomes or victims, determine guilt.",
        ),
        correct_idx=0,
        explanation="Walzer's Dirty Hands: tragic necessity can require doing an act that saves others yet leaves authentic moral guilt.",
    ),
    InquisitionQuestion(
        key="moral_luck_nagel",
        category="MORAL DILEMMA",
        title="Arrow in the Fog",
        difficulty=2,
        prompt="Two angels fire identical reckless arrows into mist. A gust deflects Angel A's bolt harmlessly; Angel B slays a child and is condemned as a murderer. What paradox is this?",
        choices=(
            "Resultant moral luck—judging blame by outcomes outside the agent's control.",
            "Strict intentionalism holding luck irrelevant to legal sentencing.",
            "Inverse causality where future guilt steers earlier wind gusts.",
            "Kantian autonomy proving external wind reveals inner malice.",
        ),
        correct_idx=0,
        explanation="Thomas Nagel's Moral Luck: we blame agents differently for factors (weather, timing) wholly outside their will.",
    ),
    InquisitionQuestion(
        key="utility_seraph",
        category="MORAL DILEMMA",
        title="Nozick's Monster",
        difficulty=2,
        prompt="A demon converts every drop of your blood into 10,000 units of cosmic ecstasy for itself, while you gain only 1 unit if spared. Simple hedonic summing demands you feed it. Who framed this?",
        choices=(
            "Robert Nozick's Utility Monster refuting unchecked aggregate utilitarianism.",
            "Bentham's hedonic calculus proving self-sacrifice is mathematically mandatory.",
            "Spinoza's determinism denying that demons experience pleasure.",
            "Aristotle's Golden Mean balancing one drop of blood per festival.",
        ),
        correct_idx=0,
        explanation="Nozick's Utility Monster shows unbounded aggregation would sacrifice every ordinary being to one hyper-efficient consumer.",
    ),
    InquisitionQuestion(
        key="williams_integrity",
        category="MORAL DILEMMA",
        title="Jim in the Courtyard",
        difficulty=3,
        prompt="A tyrant forces Jim: shoot one captive yourself, or soldiers execute all twenty. Even if killing one minimizes deaths, why does Bernard Williams reject treating Jim as a mere calculator?",
        choices=(
            "Utilitarianism alienates agents from their own moral integrity and projects.",
            "Twenty deaths are mathematically lighter than one personal murder.",
            "No moral agent is ever responsible for foreseen consequences of refusal.",
            "Coerced choices count as fully autonomous contracts.",
        ),
        correct_idx=0,
        explanation="Bernard Williams argues pure consequentialism treats agents as vessels for others' evils, erasing personal integrity.",
    ),
    InquisitionQuestion(
        key="negative_pinprick",
        category="MORAL DILEMMA",
        title="The Silencer's Calculus",
        difficulty=3,
        prompt="A Fallen Prelate claims preventing all pain is infinitely more urgent than creating joy—and concludes erasing the universe painlessly prevents every future pinprick. What flaw stalks this?",
        choices=(
            "Unbounded negative utilitarianism treats annihilation as the supreme benevolence.",
            "Positive pleasure can never outweigh even a momentary headache.",
            "Extinction increases aggregate suffering across empty centuries.",
            "A painless death violates thermodynamic conservation of soul.",
        ),
        correct_idx=0,
        explanation="Smart's Pinprick Argument: strict negative utilitarianism implies benevolent world-destruction to eliminate minor pains.",
    ),
    # ---------------- PSYCHOLOGICAL-HORROR ANGEL LESSONS ----------------
    InquisitionQuestion(
        key="hermeneutical_silence",
        category="PSYCHOLOGICAL LESSON",
        title="The Choir's Dictionary",
        difficulty=2,
        prompt="The Choir deletes the words 'coercion' and 'grief' from your liturgy, leaving only 'correction' and 'grace'. Why is losing language deadlier than iron chains?",
        choices=(
            "Hermeneutical injustice strips a victim of concepts needed to recognize their own harm.",
            "Removing harsh words cures trauma by erasing negative vocabulary.",
            "Without nouns, physical pain receptors cease firing at the spine.",
            "Silence guarantees perfect clarity beyond human misunderstanding.",
        ),
        correct_idx=0,
        explanation="Miranda Fricker's Hermeneutical Injustice: robbing someone of interpretive words traps them inside nameless dread.",
    ),
    InquisitionQuestion(
        key="theseus_feathers",
        category="PSYCHOLOGICAL LESSON",
        title="Plume by Plume",
        difficulty=2,
        prompt="Every turn, one living angel feather is plucked and replaced by a crystal-and-lead replica until zero original plumes remain—and the discarded wings are reassembled elsewhere. Who is the real Angel?",
        choices=(
            "Identity isn't an indivisible ghost; psychological continuity & chosen fidelity clash with material sameness.",
            "Replacing a single feather already kills the original soul instantly.",
            "Only the cold lead replica inherits memories, never the living mind.",
            "Both bodies cannot matter ethically unless welded back together.",
        ),
        correct_idx=0,
        explanation="Parfit & Ship of Theseus: personal identity splits across physical continuity vs. lived memory and agency.",
    ),
    InquisitionQuestion(
        key="grand_inquisitor",
        category="PSYCHOLOGICAL LESSON",
        title="The Bread of Obedience",
        difficulty=3,
        prompt="The Inquisitor whispers: 'You cursed mortals with terrible freedom; we traded their freedom for bread, certainty, and clean chains—and they thank us.' How does an Angel refute him?",
        choices=(
            "Love without freedom is livestock comfort; coerced worship hollows the soul.",
            "Freedom exists solely to maximize bread output per diocese.",
            "Unthinking obedience is morally superior whenever terror feels cozy.",
            "Mortals prefer starvation strictly over any form of community.",
        ),
        correct_idx=0,
        explanation="Dostoevsky's Grand Inquisitor: trading freedom for pacified comfort abolishes dignity and genuine love.",
    ),
    InquisitionQuestion(
        key="frankfurt_collar",
        category="PSYCHOLOGICAL LESSON",
        title="The Idle Collar",
        difficulty=3,
        prompt="A shock collar is armed to zap you ONLY if you start to flee—yet you freely choose to stand and fight without trying to run, so the collar never fires. Are you morally responsible?",
        choices=(
            "Yes, if you acted from your own will—even though no real alternative exit existed.",
            "No, responsibility demands physics-level alternate possibilities even when unused.",
            "The dormant collar performs the action retroactively through fear.",
            "Standing ground counts as forced obedience whenever chains exist nearby.",
        ),
        correct_idx=0,
        explanation="Harry Frankfurt's Counterexamples show moral agency can hinge on the will you endorsed, not unused escape doors.",
    ),
    InquisitionQuestion(
        key="banality_scribe",
        category="PSYCHOLOGICAL LESSON",
        title="The Ledger Clerk",
        difficulty=2,
        prompt="Your jailer feels zero hatred; he logs your shackles neatly just to win promotion and keep his desk tidy. Why does Arendt call this thoughtlessness monstrous?",
        choices=(
            "Refusing to think about what one does lets ordinary ambition power systematic cruelty.",
            "Lack of personal hatred absolves clerks completely under natural law.",
            "Bureaucracy can produce evil only when clerks burn with ideological rage.",
            "Efficient record-keeping reduces total suffering compared to disorganized malice.",
        ),
        correct_idx=0,
        explanation="Hannah Arendt's 'Banality of Evil': catastrophic harm often runs on shallow careers and unthinking compliance.",
    ),
    InquisitionQuestion(
        key="double_effect_seal",
        category="PSYCHOLOGICAL LESSON",
        title="Intended Pain vs. Shield",
        difficulty=3,
        prompt="Warden A breaks your ribs as an intended way to break your spirit; Angel B blasts through an undead shield knowing shrapnel will graze her own palm as a side effect. What divides them?",
        choices=(
            "Doctrine of Double Effect: intending harm as a means differs from foreseeing collateral cost.",
            "Both acts are morally identical whenever total bruising matches.",
            "Foreseeing any injury makes self-defense indistinguishable from torture.",
            "Harm used as a tool becomes good whenever the torturer smiles.",
        ),
        correct_idx=0,
        explanation="Aquinas's Double Effect distinguishes intending harm as your instrument from accepting foreseen side-cost.",
    ),
    InquisitionQuestion(
        key="simone_weil_attention",
        category="PSYCHOLOGICAL LESSON",
        title="Gravity & Grace",
        difficulty=2,
        prompt="Humiliated prisoners often pass the cruelty downward onto weaker captives—the law of moral gravity. What interrupts this cascade?",
        choices=(
            "Bearing the void without passing suffering down—unflinching, non-retaliatory attention.",
            "Doubling the blow onto the weakest novice to restore hierarchy.",
            "Pretending the pain was pleasing so memory ceases to record it.",
            "Surrendering conscience to whichever guard holds the heaviest key.",
        ),
        correct_idx=0,
        explanation="Simone Weil: 'gravity' forces pain onto inferiors; 'grace' absorbs the shock without reproducing cruelty.",
    ),
    InquisitionQuestion(
        key="witness_tyrant",
        category="PSYCHOLOGICAL LESSON",
        title="The Coerced Confession",
        difficulty=2,
        prompt="The Choir offers to spare an innocent hostage ONLY if you sign a sworn lie claiming your own mercy was heresy—erasing all moral witness forever. Why is this a horror trap?",
        choices=(
            "Weaponizing your compassion against truth forces you to erase the very standard that rescues others.",
            "Signing any lie guarantees the tyrant honors all future promises eternally.",
            "Truth matters only in geometry, never in ethical testimony.",
            "Sacrificing strangers effortlessly proves absolute saintliness.",
        ),
        correct_idx=0,
        explanation="Tyrant blackmail pits immediate rescue against destroying the moral witness and trust others depend on.",
    ),
)


class InquisitionTrial(QTE):
    """Multiple-choice sociological / ethical / horror dilemma QTE rendered on the main combat overlay."""

    def __init__(self, question: InquisitionQuestion, limit: float = 34.0, *,
                 free_action: bool = False, rng: Optional[random.Random] = None) -> None:
        super().__init__(max(8.0, float(limit)))
        self.question = question
        self.free_action = free_action
        self.cursor = 0
        self.selected_idx: Optional[int] = None
        self.title = f"CHOIR INQUISITION: {question.title.upper()}"
        self.feedback = ""

        # Shuffle answer positions per trial so the right option is never statically in slot A
        order = list(range(len(question.choices)))
        if rng is not None:
            rng.shuffle(order)
        else:
            random.Random(sum(ord(c) for c in question.key)).shuffle(order)
        self.choices: tuple[str, ...] = tuple(question.choices[i] for i in order)
        self.correct_idx: int = order.index(question.correct_idx)

    @property
    def hint(self) -> str:
        return self.question.prompt

    @property
    def time_ratio(self) -> float:
        return max(0.0, 1.0 - self.elapsed / max(self.limit, 1e-6))

    @property
    def progress(self) -> float:
        return self.time_ratio

    def choose(self, idx: int) -> None:
        if self.done:
            return
        if not 0 <= idx < len(self.choices):
            return
        self.cursor = idx
        self.selected_idx = idx
        self.success = (idx == self.correct_idx)
        self.done = True
        self.feedback = self.question.explanation

    def handle_key(self, key: str, text: str = "") -> None:
        if self.done:
            return
        k = (key or "").lower()
        if k in ("1", "2", "3", "4"):
            self.choose(int(k) - 1)
        elif k in ("up", "w"):
            self.cursor = (self.cursor - 1) % len(self.choices)
        elif k in ("down", "s"):
            self.cursor = (self.cursor + 1) % len(self.choices)
        elif k in ("return", "space"):
            self.choose(self.cursor)

    def update(self, dt: float) -> None:
        if self.done:
            return
        self.elapsed += max(0.0, float(dt))
        if self.elapsed >= self.limit:
            self.done = True
            self.success = False
            self.feedback = f"Hesitation condemned you. {self.question.explanation}"


def pick_inquisition_question(rng: random.Random, stage: int = 1,
                              recent_keys: Optional[list[str]] = None) -> InquisitionQuestion:
    """Pick an unseen sociological paradox / moral dilemma scaled gently by stage."""
    recent = set(recent_keys or ())
    max_diff = 2 if stage <= 2 else 3
    pool = [q for q in QUESTION_BANK if q.difficulty <= max_diff and q.key not in recent]
    if not pool:
        pool = [q for q in QUESTION_BANK if q.key not in recent] or list(QUESTION_BANK)
    picked = rng.choice(pool)
    if recent_keys is not None:
        recent_keys.append(picked.key)
        if len(recent_keys) > 12:
            del recent_keys[:len(recent_keys) - 12]
    return picked
