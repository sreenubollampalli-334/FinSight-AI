from collections import defaultdict
from dataclasses import replace
from datetime import date

from app.financial.metrics import ANCHOR_METRICS, METRICS, FinancialMetric
from app.financial.validation import valid_duration
from app.financial.xbrl_parser import FilingSource, ParsedSnapshot, XbrlFact
from app.schemas.financial import FactResult, FinancialFact, FiscalPeriod, ReportingPeriod
from app.services.companies import CompanyIdentity
from app.services.sec import SEC_FACTS


class FactResolver:
    def __init__(self, company: CompanyIdentity, snapshot: ParsedSnapshot,
                 sources: dict[str, FilingSource], as_of: date):
        self.company = company
        self.as_of = as_of
        self.sources = dict(sources)
        for (accession, filed, form), fields in snapshot.dei_focus.items():
            source = self.sources.get(accession)
            if source is None or (source.filed, source.form) != (filed, form):
                continue
            if any(len(values) != 1 or (getattr(source, field) is not None and getattr(source, field) not in values)
                   for field, values in fields.items()):
                self.sources.pop(accession)
                continue
            self.sources[accession] = replace(source, **{field: next(iter(values)) for field, values in fields.items()})
        sources = self.sources
        self.facts = {metric: [fact for fact in entries if self._verified_source(fact)]
                      for metric, entries in snapshot.facts.items()}
        current = defaultdict(set)
        for metric in ANCHOR_METRICS:
            for fact in self.facts.get(metric, []):
                source = sources[fact.accession]
                if (fact.start is not None and fact.end == source.report_end
                        and valid_duration(fact.start, fact.end, fact.period)):
                    current[fact.accession].add((fact.year, fact.period, fact.start, fact.end))
        self.source_periods = {accession: next(iter(periods)) for accession, periods in current.items()
                               if len(periods) == 1}
        self.ambiguous_periods = {period[:2] for periods in current.values() if len(periods) > 1
                                  for period in periods}
        self.periods = defaultdict(set)
        for period in self.source_periods.values():
            self.periods[period[:2]].add(period)
        # Amendments may contain only some facts. Match their official period end to the
        # unambiguous current-year reporting period before using an amended comparable value.
        for accession, source in sources.items():
            if accession in current or not source.form.endswith("/A") or source.filed > as_of:
                continue
            matching = {period for period in self.source_periods.values()
                        if period[3] == source.report_end and (period[1] == "FY") == source.form.startswith("10-K")}
            if len(matching) == 1:
                self.source_periods[accession] = next(iter(matching))

    def _verified_source(self, fact: XbrlFact) -> bool:
        source = self.sources.get(fact.accession)
        return bool(source and source.form == fact.form and source.filed == fact.filed
                    and source.filed <= self.as_of and fact.end <= source.report_end
                    and (source.fiscal_year is None or source.fiscal_year == fact.year)
                    and (source.fiscal_period is None or source.fiscal_period == fact.period))

    def period(self, year: int, fiscal_period: FiscalPeriod) -> tuple[ReportingPeriod | None, str]:
        matches = self.periods.get((year, fiscal_period), set())
        if len(matches) != 1:
            return None, "ambiguous_data" if matches or (year, fiscal_period) in self.ambiguous_periods else "insufficient_data"
        _, _, start, end = next(iter(matches))
        return ReportingPeriod(fiscal_year=year, fiscal_period=fiscal_period, period_start=start, period_end=end), "completed"

    def resolve(self, metric: FinancialMetric, year: int, fiscal_period: FiscalPeriod = "FY") -> FactResult:
        period, status = self.period(year, fiscal_period)
        if period is None:
            return FactResult(metric=metric, status=status, warnings=["A unique verified reporting period was not available."])
        definition = METRICS[metric]
        candidates = []
        for fact in self.facts.get(metric, []):
            source_period = self.source_periods.get(fact.accession)
            if (source_period is None or source_period[:2] != (fact.year, fact.period)
                    or fact.period != fiscal_period or fact.year < year or fact.end != period.period_end
                    or fact.start != (period.period_start if definition.duration else None)):
                continue
            candidates.append(fact)
        if not candidates:
            return FactResult(metric=metric, status="insufficient_data",
                              warnings=["No matching fact with a verified source, unit and reporting period."])
        # The latest available filing wins, including comparative restatements of the same period.
        latest = max((fact.filed, fact.form.endswith("/A")) for fact in candidates)
        candidates = [fact for fact in candidates if (fact.filed, fact.form.endswith("/A")) == latest]
        tag = min(candidates, key=lambda fact: definition.tags.index(fact.tag)).tag
        candidates = [fact for fact in candidates if fact.tag == tag]
        if len({(fact.unit, fact.value) for fact in candidates}) != 1:
            return FactResult(metric=metric, status="ambiguous_data",
                              warnings=["Conflicting values or currencies in equally recent filing evidence."])
        selected = max(candidates, key=lambda fact: fact.accession)
        source = self.sources[selected.accession]
        warnings = []
        if selected.year != year:
            warnings.append(f"Comparative value reported in fiscal year {selected.year}.")
        if selected.tag != definition.tags[0]:
            warnings.append("An alternative registered XBRL tag was selected.")
        return FactResult(metric=metric, status="completed", warnings=warnings, fact=FinancialFact(
            ticker=self.company.ticker, company_cik=self.company.cik, metric=metric,
            taxonomy=selected.taxonomy, xbrl_tag=selected.tag, value=selected.value,
            currency=selected.currency, unit=selected.unit, fiscal_year=year, fiscal_period=fiscal_period,
            filing_fiscal_year=selected.year, filing_fiscal_period=selected.period,
            period_start=selected.start, period_end=selected.end, filing_date=selected.filed,
            accession_number=selected.accession, form_type=selected.form, source_url=source.url,
            xbrl_source_url=f"{SEC_FACTS}CIK{self.company.cik}.json",
        ))
