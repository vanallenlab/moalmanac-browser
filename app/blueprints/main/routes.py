"""
routes.py

Routes for the main blueprint.
"""

import flask

from . import main_bp
from . import requests
from . import services


@main_bp.route("/", endpoint="index")
@main_bp.route("/index", methods=["GET", "POST"])
def index():
    about = requests.Local.get_about()
    terms = requests.Local.get_terms()
    return flask.render_template(
        template_name_or_list="index.html",
        about=about,
        terms=terms,
    )


@main_bp.route(
    "/biomarkers", defaults={"biomarker_id": None}, methods=["GET", "POST"]
)
@main_bp.route("/biomarkers/<biomarker_id>", endpoint="biomarkers")
def biomarkers(biomarker_id: str | None = None):
    if biomarker_id:
        record = requests.API.get_biomarker(biomarker_id=biomarker_id)
        biomarker_name = record["name"]
        processed_record = services.process_biomarker(record=record)

        biomarker_propositions = requests.API.get_search_results(
            config_organization_filter=True,
            filters=[("biomarker", biomarker_name)],
        )
        processed_propositions = services.process_propositions(
            records=biomarker_propositions
        )

        return flask.render_template(
            template_name_or_list="biomarker.html",
            biomarker=processed_record,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_biomarkers()
        all_biomarker_types = sorted(set(record["type"] for record in records))
        return flask.render_template(
            template_name_or_list="biomarkers.html",
            biomarkers=records,
            all_biomarker_types=all_biomarker_types,
        )


@main_bp.route("/contributions", methods=["GET"])
def contributions():
    records = requests.API.get_contributions(filters=[("include_records", "true")])
    return flask.render_template(
        template_name_or_list="contributions.html",
        contributions=services.process_contributions(records=records),
    )


@main_bp.route("/contributors", defaults={"contributor_id": None}, methods=["GET"])
@main_bp.route("/contributors/<contributor_id>", endpoint="contributors")
def contributors(contributor_id: str | None = None):
    if contributor_id:
        record = requests.API.get_agent(agent_id=contributor_id)
        if services.get_organization_type(record) == "regulatory agency":
            return flask.redirect(
                flask.url_for("main.organizations", organization_id=contributor_id)
            )
        agents = requests.API.get_agents()
        members = [
            agent
            for agent in agents
            if contributor_id in services.get_affiliation_ids(agent)
        ]
        # A group's contributions are those of everyone affiliated with it, directly or
        # through its member groups.
        contributor_ids = [contributor_id] + services.affiliated_agent_ids(
            agents=agents, organization_id=contributor_id
        )
        contributions = requests.API.get_contributions(
            filters=[("agent_id", agent_id) for agent_id in contributor_ids]
            + [("include_records", "true")],
        )
        return flask.render_template(
            template_name_or_list="contributor.html",
            contributor=record,
            affiliations=services.agent_affiliations(agent=record, agents=agents),
            members=sorted(members, key=lambda member: member["name"]),
            contributions_query=services.build_query_string(
                [("agent_id", agent_id) for agent_id in contributor_ids]
            ),
            contributions=services.process_contributions(records=contributions),
        )
    else:
        contributions = requests.API.get_contributions(
            filters=[("agent_type", "person"), ("include_records", "true")]
        )
        agents = requests.API.get_agents()
        records = [agent for agent in agents if agent.get("agentType") == "person"]
        for record in records:
            record["affiliations"] = services.agent_affiliations(
                agent=record, agents=agents
            )
        records = services.append_contributions_count(
            contributors=records,
            contributions=contributions,
        )
        return flask.render_template(
            template_name_or_list="contributors.html",
            contributors=sorted(records, key=lambda record: record["name"]),
            contributions=services.process_contributions(records=contributions),
        )


@main_bp.route("/diseases", defaults={"disease_id": None}, methods=["GET", "POST"])
@main_bp.route("/diseases/<path:disease_id>", endpoint="diseases")
def diseases(disease_id: str = None):
    if disease_id:
        record = requests.API.get_disease(disease_id=disease_id)
        if not record:
            # Legacy URLs used the disease name; redirect them to the id-based URL.
            legacy_record = requests.API.find_disease_by_name(name=disease_id)
            if not legacy_record:
                flask.abort(404)
            return flask.redirect(
                flask.url_for("main.diseases", disease_id=legacy_record["id"]), 
                code=301
            )
        processed_record = record

        disease_propositions = requests.API.get_search_results(
            config_organization_filter=True,
            filters=[("disease", record["name"])],
        )
        processed_propositions = services.process_propositions(
            records=disease_propositions
        )

        return flask.render_template(
            template_name_or_list="disease.html",
            disease=processed_record,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_diseases()
        return flask.render_template(
            template_name_or_list="diseases.html", diseases=records
        )


@main_bp.route("/documents", defaults={"document_id": None}, methods=["GET", "POST"])
@main_bp.route("/documents/<document_id>", endpoint="documents")
def documents(document_id: str | None = None):
    if document_id:
        record = requests.API.get_document(document_id=document_id)

        cached_indications = requests.Local.get_indications()
        document_indications = requests.API.get_indications(
            filters=[("document", document_id)],
        )
        document_indications = [
            services.process_indication(record=indication)
            for indication in document_indications
        ]
        document_indications = services.append_field_from_matching_records(
            target_list=document_indications,
            source_list=cached_indications,
            source_field="statements_count",
            new_field_name="statements_count",
            match_key="id",
        )

        document_propositions = requests.API.get_search_results(
            config_organization_filter=True,
            filters=[("document", document_id)],
        )
        processed_propositions = services.process_propositions(
            records=document_propositions,
        )

        return flask.render_template(
            template_name_or_list="document.html",
            document=record,
            indications=document_indications,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_documents()
        all_organizations = sorted(set(record["agent_name"] for record in records))
        return flask.render_template(
            template_name_or_list="documents.html",
            documents=records,
            all_organizations=all_organizations,
        )


@main_bp.route("/genes", defaults={"gene_id": None}, methods=["GET", "POST"])
@main_bp.route("/genes/<gene_id>", endpoint="genes")
def genes(gene_id: str | None = None):
    if gene_id:
        record = requests.API.get_gene(gene_id=gene_id)
        if not record:
            # Legacy URLs used the gene symbol; redirect them to the id-based URL.
            legacy_record = requests.API.find_gene_by_name(name=gene_id)
            if not legacy_record:
                flask.abort(404)
            return flask.redirect(
                flask.url_for("main.genes", gene_id=legacy_record["id"]), code=301
            )
        gene_symbol = record["name"]
        processed_record = services.process_gene(record=record)

        cached_biomarkers = requests.Local.get_biomarkers()
        gene_biomarkers = requests.API.get_biomarkers(
            config_organization_filter=True, filters=[("gene", gene_symbol)]
        )
        for biomarker in gene_biomarkers:
            biomarker["biomarker_type"] = services.get_extension_value(
                list_of_extensions=biomarker.get("extensions"), 
                name="biomarker_type",
            )
        gene_biomarkers = services.append_field_from_matching_records(
            target_list=gene_biomarkers,
            source_list=cached_biomarkers,
            source_field="propositions_count",
            new_field_name="propositions_count",
            match_key="id",
        )
        gene_biomarkers = services.append_field_from_matching_records(
            target_list=gene_biomarkers,
            source_list=cached_biomarkers,
            source_field="statements_count",
            new_field_name="statements_count",
            match_key="id",
        )

        gene_propositions = requests.API.get_search_results(
            config_organization_filter=True, filters=[("gene", gene_symbol)]
        )
        processed_propositions = services.process_propositions(
            records=gene_propositions
        )

        return flask.render_template(
            template_name_or_list="gene.html",
            gene=processed_record,
            biomarkers=gene_biomarkers,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_genes()
        return flask.render_template(template_name_or_list="genes.html", genes=records)


@main_bp.route("/indications", defaults={"indication_id": None}, methods=["GET", "POST"])
@main_bp.route("/indications/<indication_id>", endpoint="indications")
def indications(indication_id: str | None = None):
    if indication_id:
        record = requests.API.get_indication(indication_id=indication_id)
        processed_record = services.process_indication(record=record)

        # Indications that do not require a biomarker have no statements by design.
        indication_propositions = (
            requests.API.get_search_results(
                config_organization_filter=False,
                filters=[("indication", indication_id)],
            )
            if processed_record["requires_biomarker"]
            else []
        )
        processed_propositions = services.process_propositions(
            records=indication_propositions
        )

        return flask.render_template(
            template_name_or_list="indication.html",
            indication=processed_record,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_indications()
        active_indications = [
            record
            for record in records
            if record.get("status") in services.ACTIVE_INDICATION_STATUSES
        ]
        all_organizations = sorted(
            {record["agent_name"] for record in active_indications}
        )

        return flask.render_template(
            template_name_or_list="indications.html",
            indications=active_indications,
            all_organizations=all_organizations,
        )


@main_bp.route("/organizations", defaults={"organization_id": None}, methods=["GET"])
@main_bp.route("/organizations/<organization_id>", endpoint="organizations")
def organizations(organization_id):
    if organization_id:
        record = requests.API.get_organization(organization_id=organization_id)
        if not record:
            # Legacy URLs used the short name (e.g. fda); redirect them to the agent id (e.g. agent:org:fda).
            legacy_id = services.organization_id_from_short_name(organization_id)
            if legacy_id == organization_id or not requests.API.get_organization(organization_id=legacy_id):
                flask.abort(404)
            return flask.redirect(
                flask.url_for("main.organizations", organization_id=legacy_id), code=301
            )
        cached_documents = requests.Local.get_documents()
        organization_documents = requests.API.get_documents(
            config_organization_filter=False,
            filters=[("agent_id", organization_id)],
        )
        organization_documents = services.append_field_from_matching_records(
            target_list=organization_documents,
            source_list=cached_documents,
            source_field="indications_count",
            new_field_name="indications_count",
            match_key="id",
        )
        organization_documents = services.append_field_from_matching_records(
            target_list=organization_documents,
            source_list=cached_documents,
            source_field="statements_count",
            new_field_name="statements_count",
            match_key="id",
        )

        cached_indications = requests.Local.get_indications()
        organization_indications = requests.API.get_indications(
            filters=[("agent_id", organization_id)],
            config_organization_filter=False,
        )
        organization_indications = [
            services.process_indication(record=indication)
            for indication in organization_indications
        ]
        organization_indications = services.append_field_from_matching_records(
            target_list=organization_indications,
            source_list=cached_indications,
            source_field="statements_count",
            new_field_name="statements_count",
            match_key="id",
        )

        organization_propositions = requests.API.get_search_results(
            config_organization_filter=True,
            # Filter for query will be contained already within organization filters
            # of the browser's instance
        )
        filtered_propositions = services.filter_search_results_required_organization(
            records=organization_propositions,
            organization_id=organization_id,
        )
        processed_propositions = services.process_propositions(
            records=filtered_propositions
        )
        response_organizations = services.extract_organizations(
            propositions=processed_propositions
        )

        return flask.render_template(
            template_name_or_list="organization.html",
            organization=record,
            documents=organization_documents,
            indications=organization_indications,
            propositions_by_category=processed_propositions,
            organizations=response_organizations,
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_organizations()
        return flask.render_template(
            template_name_or_list="organizations.html",
            organizations=records,
        )


@main_bp.route("/propositions", defaults={"proposition_id": None}, methods=["GET"])
@main_bp.route("/propositions/<proposition_id>", endpoint="propositions")
def propositions(proposition_id: str | None = None):
    if proposition_id:
        record = requests.API.get_proposition(proposition_id=proposition_id)
        processed = services.process_proposition(record=record)

        proposition_statements = requests.API.get_statements(
            config_organization_filter=True,
            filters=[("proposition_id", proposition_id)],
        )
        processed_statements = services.process_statements(
            records=proposition_statements
        )

        return flask.render_template(
            template_name_or_list="proposition.html",
            proposition=processed,
            statements=processed_statements,
            organization_filters=services.build_query_string(
                requests.API.get_config_organization_filters()
            ),
        )
    show_all = flask.request.args.get("scope") == "all"
    if show_all:
        # Every proposition in the database, for curation. Propositions without statements are absent from
        # search results, so they get no per-organization aggregates and show "None" for organizations.
        records = requests.API.get_propositions()
        records = services.append_field_from_matching_records(
            target_list=records,
            source_list=requests.API.get_search_results(config_organization_filter=False),
            source_field="aggregates",
            new_field_name="aggregates",
            match_key="id",
        )
    else:
        records = requests.API.get_search_results(config_organization_filter=True)
    processed = services.process_propositions(records=records)
    response_organizations = services.extract_organizations(propositions=processed)
    return flask.render_template(
        template_name_or_list="propositions.html",
        propositions_by_category=processed,
        organizations=response_organizations,
        filter_options=services.extract_proposition_filter_options(
            propositions=processed.get("VariantTherapeuticResponseProposition", [])
        ),
        show_all=show_all,
    )


@main_bp.route("/search", methods=["GET"])
def search():
    query = flask.request.args.get("q", "").strip()
    if not query:
        return flask.render_template(
            template_name_or_list="search.html",
            query=query,
            results=[],
        )

    results = requests.Local.search_terms(query=query)
    if len(results) == 1:
        return flask.redirect(results[0]["url"])

    for term in results:
        if term["rank"] == 3:
            term["snippet"] = services.term_snippet(
                text=term["record_description"], query=query
            )
    # (type, plural) pairs: rows are filtered by the singular type, and the filter lists the plural.
    all_types = [
        (term_type, plural)
        for term_type, plural, _, _ in services.TERM_TABLES.values()
        if any(term["type"] == term_type for term in results)
    ]
    return flask.render_template(
        template_name_or_list="search.html",
        query=query,
        results=results,
        all_types=all_types,
    )


@main_bp.route("/search/terms.json", methods=["GET"])
def search_terms():
    """
    Serves the term search boxes' suggestions (see services.process_search_terms), which app.js fetches when a box is
    first focused. Browsers reuse the response for an hour and then revalidate it with its ETag.
    """
    terms = services.process_search_terms(terms=requests.Local.get_terms())
    response = flask.jsonify(terms)
    response.cache_control.public = True
    response.cache_control.max_age = 3600
    response.add_etag()
    return response.make_conditional(flask.request)


@main_bp.route("/statements", defaults={"statement_id": None}, methods=["GET"])
@main_bp.route("/statements/<statement_id>", endpoint="statements")
def statements(statement_id: str | None = None):
    if statement_id:
        record = requests.API.get_statement(statement_id=statement_id)
        processed = services.process_statement(record=record)
        return flask.render_template(
            template_name_or_list="statement.html",
            statement=processed,
        )
    else:
        records = requests.Local.get_statements()
        # Cached statement summaries carry only the organization's short name, so it serves as the filter value too.
        organizations = sorted(
            set(record["organization"] for record in records if record["organization"])
        )
        return flask.render_template(
            template_name_or_list="statements.html",
            statements=records,
            organizations=[{"id": name, "name": name} for name in organizations],
            filter_options=services.extract_proposition_filter_options(
                propositions=[record["proposition"] for record in records]
            ),
        )


@main_bp.route("/therapies", defaults={"therapy_id": None}, methods=["GET", "POST"])
@main_bp.route("/therapies/<path:therapy_id>", endpoint="therapies")
def therapies(therapy_id: str | None = None):
    if therapy_id:
        record = requests.API.get_therapy(therapy_id=therapy_id)
        if not record:
            # Legacy URLs used the therapy name; redirect them to the id-based URL.
            legacy_record = requests.API.find_therapy_by_name(name=therapy_id)
            if not legacy_record:
                flask.abort(404)
            return flask.redirect(
                flask.url_for("main.therapies", therapy_id=legacy_record["id"]), code=301
            )
        processed_record = services.process_therapy(record=record)

        therapy_propositions = requests.API.get_search_results(
            config_organization_filter=True, filters=[("therapy", record["name"])]
        )
        processed_propositions = services.process_propositions(
            records=therapy_propositions
        )

        return flask.render_template(
            template_name_or_list="therapy.html",
            therapy=processed_record,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )
    else:
        records = requests.Local.get_therapies()
        all_therapy_types = sorted(set(record["therapy_type"] for record in records))
        all_therapy_strategies = sorted(
            set(strategy for record in records for strategy in record["therapy_strategy"]),
            key=str.lower,
        )
        return flask.render_template(
            template_name_or_list="therapies.html",
            therapies=records,
            all_therapy_types=[{"id": name, "name": name} for name in all_therapy_types],
            all_therapy_strategies=[{"id": name, "name": name} for name in all_therapy_strategies],
        )


@main_bp.route("/therapy-groups", defaults={"therapy_group_id": None}, methods=["GET"])
@main_bp.route("/therapy-groups/<therapy_group_id>", endpoint="therapy_groups")
def therapy_groups(therapy_group_id: str | None = None):
    if therapy_group_id:
        record = requests.API.get_therapy_group(therapy_group_id=therapy_group_id)
        if not record:
            flask.abort(404)
        record["therapies"] = services.sort_dicts_by_key(data=record["therapies"], key="name")

        # Search matches propositions with any of the named therapies, so keep only those for this group.
        therapy_propositions = requests.API.get_search_results(
            config_organization_filter=True, filters=[("therapy", record["therapies"][0]["name"])]
        )
        group_propositions = [
            proposition
            for proposition in therapy_propositions
            if proposition.get("objectTherapeutic", {}).get("id") == therapy_group_id
        ]
        processed_propositions = services.process_propositions(records=group_propositions)

        return flask.render_template(
            template_name_or_list="therapy_group.html",
            therapy_group=record,
            propositions_by_category=processed_propositions,
            organizations=services.extract_organizations(propositions=processed_propositions),
            filter_options=services.extract_proposition_filter_options(
                propositions=processed_propositions.get("VariantTherapeuticResponseProposition", [])
            ),
        )

    records = requests.Local.get_therapy_groups()
    all_therapies = {
        therapy["id"]: therapy for record in records for therapy in record["therapies"]
    }
    return flask.render_template(
        template_name_or_list="therapy_groups.html",
        therapy_groups=records,
        all_therapies=services.sort_dicts_by_key(data=list(all_therapies.values()), key="name"),
    )
