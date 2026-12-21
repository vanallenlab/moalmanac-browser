import argparse
import configparser
import flask
import json
import os
import pandas
import requests
import sys
import sqlalchemy

from requests.utils import dict_to_sequence

from sqlalchemy.orm import sessionmaker

from . import create_app
from . import database
from . import models
from .blueprints.main import services


class Process:
    @staticmethod
    def active_indications(indication_records):
        """
        Subsets indication records to those with an active status (Approved or Accelerated).

        Args:
            indication_records (pandas.DataFrame): Indication records, with a `status` column.

        Returns:
            pandas.DataFrame: The indication records with an active status.
        """
        return indication_records.loc[
            indication_records["status"].isin(services.ACTIVE_INDICATION_STATUSES)
        ]

    @classmethod
    def agents(cls, document_records, indication_records):
        counts_by_documents = document_records.groupby(["agent_name"])[
            "statements_count"
        ].sum()
        counts_by_indications = indication_records.groupby(["agent_name"])[
            "statements_count"
        ].sum()
        for organization in counts_by_documents.index:
            if counts_by_documents[organization] != counts_by_indications[organization]:
                raise ValueError(
                    f"Statements counts for {organization} do not match between documents and indications"
                )

        agent_columns = {
            "agent_id": "id",
            "agent_name": "name",
            "agent_description": "description",
            "agent_last_updated": "last_updated",
            "agent_type": "agent_type",
        }
        counts_by_agent = (
            document_records
            .loc[:, list(agent_columns)]
            .rename(columns=agent_columns)
            .drop_duplicates()
        )
        counts_by_agent["documents_count"] = (
            counts_by_agent.loc[:, "name"]
            .map(
                document_records
                .loc[:, ["agent_name", "id"]]
                .drop_duplicates()
                .loc[:, "agent_name"]
                .value_counts()
            )
        )
        active_indication_records = cls.active_indications(
            indication_records=indication_records
        )
        counts_by_agent["indications_count"] = (
            counts_by_agent
            .loc[:, "name"]
            .map(
                active_indication_records
                .loc[:, ["agent_name", "id"]]
                .drop_duplicates()
                .loc[:, "agent_name"]
                .value_counts()
            )
        )
        counts_by_agent["statements_count"] = (
            counts_by_agent
            .loc[:, "name"]
            .map(counts_by_documents)
        )
        return counts_by_agent

    @classmethod
    def biomarkers(cls, biomarker_records):
        biomarker_to_proposition_count = cls.get_counts(
            ids=biomarker_records.get("id").unique(),
            dataframe=biomarker_records,
            id_column="id",
            count_column="proposition_id",
        )
        biomarker_to_statement_count = cls.get_counts(
            ids=biomarker_records.get("id").unique(),
            dataframe=biomarker_records,
            id_column="id",
            count_column="statement_id",
        )
        biomarker_records["propositions_count"] = biomarker_records.get("id").map(
            biomarker_to_proposition_count
        )
        biomarker_records["statements_count"] = biomarker_records.get("id").map(
            biomarker_to_statement_count
        )
        return biomarker_records.drop(
            ["proposition_id", "statement_id"], axis="columns"
        ).drop_duplicates()

    @classmethod
    def diseases(cls, disease_records):
        disease_to_proposition_count = cls.get_counts(
            ids=disease_records.get("id").unique(),
            dataframe=disease_records,
            id_column="id",
            count_column="proposition_id",
        )
        disease_to_statement_count = cls.get_counts(
            ids=disease_records.get("id").unique(),
            dataframe=disease_records,
            id_column="id",
            count_column="statement_id",
        )
        disease_records["propositions_count"] = disease_records.get("id").map(
            disease_to_proposition_count
        )
        disease_records["statements_count"] = disease_records.get("id").map(
            disease_to_statement_count
        )
        return disease_records.drop(
            ["proposition_id", "statement_id"], axis="columns"
        ).drop_duplicates()

    @classmethod
    def documents(cls, document_records, indication_records):
        document_to_statement_count = cls.get_counts(
            ids=document_records.get("id").unique(),
            dataframe=document_records,
            id_column="id",
            count_column="statement_id",
        )
        document_to_indication_count = cls.get_counts(
            ids=document_records.get("id").unique(),
            dataframe=indication_records,
            id_column="document_id",
            count_column="id",
        )
        # this is required for python 3.12 and pandas 2.2 to opt into future behavior for type downcasting
        with pandas.option_context("future.no_silent_downcasting", True):
            document_records["indications_count"] = (
                document_records.get("id")
                .astype(str)
                .replace(document_to_indication_count)
                .astype(int)
            )
            document_records["statements_count"] = (
                document_records.get("id")
                .astype(str)
                .replace(document_to_statement_count)
                .astype(int)
            )
        return document_records.drop("statement_id", axis="columns").drop_duplicates()

    @classmethod
    def genes(cls, gene_records):
        gene_to_biomarker_count = cls.get_counts(
            ids=gene_records.get("id").unique(),
            dataframe=gene_records,
            id_column="id",
            count_column="biomarker_id",
        )
        gene_to_proposition_count = cls.get_counts(
            ids=gene_records.get("id").unique(),
            dataframe=gene_records,
            id_column="id",
            count_column="proposition_id",
        )
        gene_to_statement_count = cls.get_counts(
            ids=gene_records.get("id").unique(),
            dataframe=gene_records,
            id_column="id",
            count_column="statement_id",
        )
        gene_records["biomarkers_count"] = gene_records.get("id").map(
            gene_to_biomarker_count
        )
        gene_records["propositions_count"] = gene_records.get("id").map(
            gene_to_proposition_count
        )
        gene_records["statements_count"] = gene_records.get("id").map(
            gene_to_statement_count
        )
        return gene_records.drop(
            ["biomarker_id", "proposition_id", "statement_id"], axis="columns"
        ).drop_duplicates()

    @classmethod
    def get_biomarker(cls, record, proposition_id, statement_id):
        extensions = record.get("extensions")
        biomarker_type = services.get_extension_value(
            list_of_extensions=extensions, name="biomarker_type"
        )
        return {
            "id": record.get("id"),
            "name": record.get("name"),
            "description": record.get("description"),
            "type": biomarker_type,
            "proposition_id": proposition_id,
            "statement_id": statement_id,
        }

    @staticmethod
    def get_counts(ids, dataframe, id_column, count_column):
        dictionary = {}
        for item_id in ids:
            counts = (
                dataframe.loc[dataframe[id_column].eq(item_id), count_column]
                .drop_duplicates()
                .shape[0]
            )
            dictionary[item_id] = counts
        return dictionary

    @classmethod
    def get_disease(cls, record, proposition_id, statement_id):
        # True for solid tumors, False for hematological malignancies, None if the API doesn't say.
        solid_tumor = next(
            (ext["value"] for ext in record.get("extensions") or [] if ext["name"] == "solid_tumor"),
            None,
        )
        return {
            "id": record.get("id"),
            "name": record.get("name"),
            "description": record.get("description"),
            "solid_tumor": solid_tumor,
            "proposition_id": proposition_id,
            "statement_id": statement_id,
        }

    @classmethod
    def get_document(cls, record, statement_id):
        extensions = record.get("extensions")
        agent = [ext for ext in extensions if ext['name'] == "agent"][0]['value']
        return {
            "id": record.get("id"),
            "name": record.get("name"),
            "description": record.get("description"),
            "url": record.get("urls")[0],
            "agent_id": agent.get("id"),
            "agent_name": agent.get("name"),
            "agent_description": agent.get("description"),
            "agent_last_updated": agent.get("last_updated"),
            "agent_type": agent.get("agentType"),
            "statement_id": statement_id,
        }

    @staticmethod
    def get_value_by_name(data, name):
        """
        Retrieve the 'value' corresponding to the given 'name' from a list of dictionaries.

        Parameters:
            data (list of dict): List containing dictionaries with 'name' and 'value' keys.
            name (str): The name to search for.

        Returns:
            The value associated with the given name.

        Raises:
            ValueError: If the name is not found in the list.
        """
        for item in data:
            if item.get("name") == name:
                return item.get("value")
        raise ValueError(f"Name '{name}' not found in data.")

    @classmethod
    def get_gene(cls, record, biomarker_id, proposition_id, statement_id):
        return {
            "id": record.get("id"),
            "name": record.get("name"),
            "description": record.get("description"),
            "biomarker_id": biomarker_id,
            "proposition_id": proposition_id,
            "statement_id": statement_id,
        }

    @classmethod
    def get_indication(cls, record, statement_id):
        reported_in = record.get("reportedIn") or []
        document = reported_in[0] if reported_in else {}
        agent = services.get_extension_value(
            list_of_extensions=document.get("extensions"), name="agent", default={}
        )
        return {
            "id": record.get("id"),
            "description": record.get("description"),
            "document_id": document.get("id"),
            "document_name": document.get("name"),
            "agent_id": agent.get("id"),
            "agent_name": agent.get("name"),
            "agent_description": agent.get("description"),
            "agent_last_updated": agent.get("last_updated"),
            "status": services.get_extension_value(
                list_of_extensions=record.get("extensions"), name="status"
            ),
            "requires_biomarker": services.get_extension_value(
                list_of_extensions=record.get("extensions"),
                name="requires biomarker",
                default=True,
            ),
            "statement_id": statement_id,
        }

    @classmethod
    def get_therapeutic(cls, record, proposition_id, statement_id):
        if "therapies" in record:
            therapies = []
            for therapy in record.get("therapies"):
                therapy_type = [
                    ext.get("value")
                    for ext in therapy.get("extensions")
                    if ext.get("name") == "therapy_type"
                ][0]
                therapies.append(
                    {
                        "id": therapy.get("id"),
                        "name": therapy.get("name"),
                        "description": therapy.get("description"),
                        "therapy_strategy": cls.get_therapy_strategy(record=therapy),
                        "therapy_type": therapy_type,
                        "proposition_id": proposition_id,
                        "statement_id": statement_id,
                    }
                )
            return therapies
        else:
            therapy = record
            therapy_type = [
                ext.get("value")
                for ext in therapy.get("extensions")
                if ext.get("name") == "therapy_type"
            ][0]
            return [
                {
                    "id": therapy.get("id"),
                    "name": therapy.get("name"),
                    "description": therapy.get("description"),
                    "therapy_strategy": cls.get_therapy_strategy(record=therapy),
                    "therapy_type": therapy_type,
                    "proposition_id": proposition_id,
                    "statement_id": statement_id,
                }
            ]

    @staticmethod
    def get_therapy_strategy(record):
        """
        Returns a therapy's strategies (mechanisms of action) from its `therapy_strategy` extension.

        Args:
            record (dict): A therapy record.

        Returns:
            str: A JSON list of the therapy's strategies, sorted. A string, so that therapy records can be deduplicated.
        """
        strategies = [
            ext.get("value")
            for ext in record.get("extensions") or []
            if ext.get("name") == "therapy_strategy"
        ]
        return json.dumps(sorted(strategies[0] if strategies else []))

    @classmethod
    def get_therapy_group(cls, record, proposition_id, statement_id):
        """
        Builds a therapy group record from an `objectTherapeutic` that contains multiple therapies.

        Args:
            record (dict): The `objectTherapeutic` of a proposition.
            proposition_id (str): The id of the proposition.
            statement_id (str): The id of the statement.

        Returns:
            dict | None: The therapy group's id and member therapies, sorted by name, or None if the record is a
                single therapy.
        """
        if "therapies" not in record:
            return None
        therapies = [
            {"id": therapy.get("id"), "name": therapy.get("name")}
            for therapy in record.get("therapies")
        ]
        return {
            "id": record.get("id"),
            "therapies": services.sort_dicts_by_key(data=therapies, key="name"),
            "proposition_id": proposition_id,
            "statement_id": statement_id,
        }

    @classmethod
    def indications(cls, indication_records, all_indications):
        """
        Builds one record per indication for the enabled organizations, including indications without any
        statements and indications that are Superseded or Withdrawn, with each indication's statements count.

        Args:
            indication_records (pandas.DataFrame): Indication records derived from statements, one row per
                indication and statement.
            all_indications (list[dict]): Every indication record from the API for the enabled organizations.

        Returns:
            pandas.DataFrame: One row per indication, with a `statements_count` column.
        """
        indication_to_statement_count = cls.get_counts(
            ids=indication_records.get("id").unique(),
            dataframe=indication_records,
            id_column="id",
            count_column="statement_id",
        )
        api_records = pandas.DataFrame(
            [
                cls.get_indication(record=record, statement_id=None)
                for record in all_indications
            ]
        )
        records = (
            pandas.concat([indication_records, api_records], ignore_index=True)
            .drop("statement_id", axis="columns")
            .drop_duplicates(subset="id")
        )
        records["statements_count"] = (
            records.get("id").map(indication_to_statement_count).fillna(0).astype(int)
        )
        return records

    @classmethod
    def propositions(cls, statements):
        return {statement.get("proposition").get("id") for statement in statements}

    @classmethod
    def statements(cls, records, all_indications):
        agent_records = []
        biomarker_records = []
        disease_records = []
        document_records = []
        gene_records = []
        indication_records = []
        therapy_records = []
        therapy_group_records = []
        for record in records:
            statement_id = record.get("id")
            for document in record.get("reportedIn"):
                # Deprecated documents (e.g. dated FDA labels) are not cached; they are
                # surfaced by id through the API instead.
                document_status = services.get_extension_value(
                    list_of_extensions=document.get("extensions"), name="status"
                )
                if document_status == "Deprecated":
                    continue
                record_document = cls.get_document(
                    record=document,
                    statement_id=statement_id,
                )
                document_records.append(record_document)

            indication = services.get_extension_value(
                list_of_extensions=record.get("extensions"), name="indication"
            )
            if indication:
                record_indication = cls.get_indication(
                    record=indication,
                    statement_id=statement_id,
                )
                indication_records.append(record_indication)

            proposition = record.get("proposition")
            biomarker_criteria = services.get_extension_value(
                list_of_extensions=proposition.get("extensions"),
                name="biomarkers",
                default=[],
            )
            for criterion in biomarker_criteria:
                biomarker = criterion.get("subject")
                record_biomarker = cls.get_biomarker(
                    record=biomarker,
                    proposition_id=proposition.get("id"),
                    statement_id=statement_id,
                )
                biomarker_records.append(record_biomarker)
                for gene in services.extract_biomarker_genes(biomarker=biomarker):
                    record_gene = cls.get_gene(
                        record=gene,
                        biomarker_id=biomarker.get("id"),
                        proposition_id=proposition.get("id"),
                        statement_id=statement_id,
                    )
                    gene_records.append(record_gene)

            record_disease = cls.get_disease(
                record=proposition.get("conditionQualifier"),
                proposition_id=proposition.get("id"),
                statement_id=statement_id,
            )
            disease_records.append(record_disease)

            record_therapeutic = cls.get_therapeutic(
                record=proposition.get("objectTherapeutic"),
                proposition_id=proposition.get("id"),
                statement_id=statement_id,
            )
            therapy_records.extend(record_therapeutic)

            record_therapy_group = cls.get_therapy_group(
                record=proposition.get("objectTherapeutic"),
                proposition_id=proposition.get("id"),
                statement_id=statement_id,
            )
            if record_therapy_group:
                therapy_group_records.append(record_therapy_group)

        biomarker_records = pandas.DataFrame(biomarker_records)
        disease_records = pandas.DataFrame(disease_records)
        document_records = pandas.DataFrame(document_records)
        gene_records = pandas.DataFrame(gene_records)
        indication_records = pandas.DataFrame(indication_records)
        therapy_records = pandas.DataFrame(therapy_records)

        biomarker_records = cls.biomarkers(biomarker_records=biomarker_records)
        disease_records = cls.diseases(disease_records=disease_records)
        gene_records = cls.genes(gene_records=gene_records)
        indication_records = cls.indications(
            indication_records=indication_records,
            all_indications=all_indications,
        )
        active_indication_records = cls.active_indications(
            indication_records=indication_records
        )
        document_records = cls.documents(
            document_records=document_records,
            indication_records=active_indication_records,
        )
        agent_records = cls.agents(
            document_records=document_records,
            indication_records=indication_records,
        )
        therapy_records = cls.therapies(therapy_records=therapy_records)
        therapy_group_records = cls.therapy_groups(
            therapy_group_records=therapy_group_records
        )

        propositions = cls.propositions(statements=records)

        return {
            "agents": agent_records.to_dict(orient="records"),
            "biomarkers": biomarker_records.to_dict(orient="records"),
            "diseases": disease_records.to_dict(orient="records"),
            "documents": document_records.to_dict(orient="records"),
            "genes": gene_records.to_dict(orient="records"),
            "indications": indication_records.to_dict(orient="records"),
            "therapies": therapy_records.to_dict(orient="records"),
            "therapy_groups": therapy_group_records,
            "documents_count": document_records.to_dict(orient="records").__len__(),
            "indications_count": active_indication_records.shape[0],
            "organizations_count": agent_records.to_dict(orient="records").__len__(),
            "propositions_count": propositions.__len__(),
            "statements_count": records.__len__(),
        }

    @classmethod
    def therapies(cls, therapy_records):
        therapy_to_proposition_count = cls.get_counts(
            ids=therapy_records.get("id").unique(),
            dataframe=therapy_records,
            id_column="id",
            count_column="proposition_id",
        )
        therapy_to_statement_count = cls.get_counts(
            ids=therapy_records.get("id").unique(),
            dataframe=therapy_records,
            id_column="id",
            count_column="statement_id",
        )
        therapy_records["propositions_count"] = therapy_records.get("id").map(
            therapy_to_proposition_count
        )
        therapy_records["statements_count"] = therapy_records.get("id").map(
            therapy_to_statement_count
        )
        return therapy_records.drop(
            ["proposition_id", "statement_id"], axis="columns"
        ).drop_duplicates()

    @classmethod
    def therapy_groups(cls, therapy_group_records):
        """
        Builds one record per therapy group, with each group's propositions and statements counts.

        Args:
            therapy_group_records (list[dict]): Therapy group records derived from statements, one per statement.

        Returns:
            list[dict]: One record per therapy group, with `propositions_count` and `statements_count` keys.
        """
        groups = {}
        for record in therapy_group_records:
            group = groups.setdefault(
                record["id"],
                {
                    "id": record["id"],
                    "therapies": record["therapies"],
                    "propositions": set(),
                    "statements": set(),
                },
            )
            group["propositions"].add(record["proposition_id"])
            group["statements"].add(record["statement_id"])
        return [
            {
                "id": group["id"],
                "therapies": group["therapies"],
                "propositions_count": len(group.pop("propositions")),
                "statements_count": len(group.pop("statements")),
            }
            for group in groups.values()
        ]


class Requests:
    @staticmethod
    def check_request(response, failure_message):
        if response.status_code not in [200, 201, 202, 204]:
            sys.exit(f"{failure_message}: {response.status_code}")
        else:
            return response

    @staticmethod
    def return_json(response):
        return response.json()

    @staticmethod
    def get_request(request):
        request = request.replace(" ", "%20")
        return requests.get(request)

    @classmethod
    def get_service(cls, root_url):
        request = f"{root_url}/about"
        response = cls.get_request(request=request)
        return cls.check_request(
            response=response,
            failure_message=f"Failed to get service information from moalmanac api at {root_url}",
        )

    @classmethod
    def get_organizations(cls, root_url):
        request = f"{root_url}/agents?organization_type=regulatory%20agency"
        response = cls.get_request(request=request)
        return cls.check_request(
            response=response,
            failure_message=f"Failed to get organizations from moalmanac api at {root_url}",
        )

    @classmethod
    def get_indications(cls, root_url, filters=None):
        request = f"{root_url}/indications?include_deprecated=true"
        if filters:
            request = f"{request}&{'&'.join(filters)}"
        response = cls.get_request(request=request)
        return cls.check_request(
            response=response,
            failure_message=f"Failed to get indications from moalmanac api at {root_url}",
        )

    @classmethod
    def get_statements(cls, root_url, filters=None):
        request = f"{root_url}/statements"
        if filters:
            request = f"{request}?{'&'.join(filters)}"
        response = cls.get_request(request=request)
        return cls.check_request(
            response=response,
            failure_message=f"Failed to get statements from moalmanac api at {root_url}",
        )


class SQL:
    @classmethod
    def add_about(cls, record, session):
        about = models.About(
            last_updated=record.get("last_updated"),
            release=record.get("release"),
            documents_count=record.get("documents_count"),
            indications_count=record.get("indications_count"),
            organizations_count=record.get("organizations_count"),
            propositions_count=record.get("propositions_count"),
            statements_count=record.get("statements_count"),
        )
        session.add(about)

    @classmethod
    def add_agents(cls, records, session):
        for record in records:
            agent = models.Agents(
                id=record.get("id"),
                name=record.get("name"),
                description=record.get("description"),
                last_updated=record.get("last_updated"),
                documents_count=record.get("documents_count"),
                indications_count=record.get("indications_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(agent)

    @classmethod
    def add_biomarkers(cls, records, session):
        for record in records:
            biomarker = models.Biomarkers(
                id=record.get("id"),
                name=record.get("name"),
                type=record.get("type"),
                propositions_count=record.get("propositions_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(biomarker)
            session.commit()

    @classmethod
    def add_diseases(cls, records, session):
        for record in records:
            disease = models.Diseases(
                id=record.get("id"),
                name=record.get("name"),
                solid_tumor=None if record.get("solid_tumor") is None else bool(record.get("solid_tumor")),
                propositions_count=record.get("propositions_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(disease)

    @classmethod
    def add_documents(cls, records, session):
        for record in records:
            document = models.Documents(
                id=record.get("id"),
                name=record.get("name"),
                description=record.get("description"),
                url=record.get("url"),
                agent_id=record.get("agent_id"),
                agent_name=record.get("agent_name"),
                indications_count=record.get("indications_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(document)

    @classmethod
    def add_genes(cls, records, session):
        for record in records:
            gene = models.Genes(
                id=record.get("id"),
                name=record.get("name"),
                biomarkers_count=record.get("biomarkers_count"),
                propositions_count=record.get("propositions_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(gene)

    @classmethod
    def add_indications(cls, records, session):
        for record in records:
            indication = models.Indications(
                id=record.get("id"),
                description=record.get("description"),
                document_id=record.get("document_id"),
                document_name=record.get("document_name"),
                agent_id=record.get("agent_id"),
                agent_name=record.get("agent_name"),
                status=record.get("status"),
                requires_biomarker=bool(record.get("requires_biomarker", True)),
                statements_count=record.get("statements_count"),
            )
            session.add(indication)

    @classmethod
    def add_statements(cls, records, session):
        for record in records:
            summary = services.process_statement_summary(record=record)
            statement = models.Statements(
                id=summary.get("id"),
                json_data=json.dumps(summary),
            )
            session.add(statement)

    @classmethod
    def add_terms(cls, results, session):
        """
        Adds searchable terms for each record type, keyed by the cache table (and route) they belong to.

        Args:
            results (dict): The output of `Process.statements`.
            session (sqlalchemy.orm.Session): A session instance.
        """
        terms = []
        for table in ["biomarkers", "diseases", "documents", "genes", "therapies"]:
            for record in results[table]:
                terms.append((table, record.get("id"), record.get("name"), record.get("description")))
        for record in results["agents"]:
            if record.get("agent_type") != "organization":
                continue
            terms.append(("agents", record.get("id"), record.get("name"), record.get("description")))
        for record in results["indications"]:
            terms.append(("indications", record.get("id"), None, record.get("description")))

        for count, (table, record_id, record_name, record_description) in enumerate(terms):
            term = models.Terms(
                id=count,
                table=table,
                record_id=record_id,
                record_name=cls.none_if_missing(record_name),
                record_description=cls.none_if_missing(record_description),
            )
            session.add(term)

    @classmethod
    def add_therapies(cls, records, session):
        for record in records:
            therapy = models.Therapies(
                id=record.get("id"),
                name=record.get("name"),
                therapy_strategy=record.get("therapy_strategy"),
                therapy_type=record.get("therapy_type"),
                propositions_count=record.get("propositions_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(therapy)

    @classmethod
    def add_therapy_groups(cls, records, session):
        for record in records:
            therapy_group = models.TherapyGroups(
                id=record.get("id"),
                therapies=json.dumps(record.get("therapies")),
                propositions_count=record.get("propositions_count"),
                statements_count=record.get("statements_count"),
            )
            session.add(therapy_group)

    @staticmethod
    def none_if_missing(value):
        """
        Converts missing values (None or pandas NaN) to None.

        Args:
            value: The value to check.

        Returns:
            The value, or None if it is missing.
        """
        return None if pandas.isna(value) else value


class Indications:
    @classmethod
    def get(cls, agency_preferences, api):
        filters = Statements.make_organization_filter(settings=agency_preferences)
        response = Requests.get_indications(root_url=api, filters=filters)
        return response.json()["data"]


class Service:
    @classmethod
    def get(cls, api):
        response = Requests.get_service(root_url=api)
        if response.status_code == 200:
            return response.json()["service"]
        else:
            return f"Something went wrong getting service from {api}."


class Statements:
    @staticmethod
    def make_organization_filter(settings):
        return [
            f"agent_id=agent:org:{agency.lower()}"
            for agency, value in settings.items()
            if value.lower() == "true"
        ]

    @classmethod
    def get(cls, agency_preferences, api):
        filters = cls.make_organization_filter(settings=agency_preferences)
        response = Requests.get_statements(root_url=api, filters=filters)
        if response.status_code == 200:
            return response.json()["data"]
        else:
            return f"Something went wrong getting statements from {api} with filters: {filters}"


CONFIG_PATHS = [
    "deploy/default/config.ini",
    "deploy/ie/config.ini",
    "deploy/ca/config.ini",
]


def delete_sqlite_db(path):
    if os.path.exists(path):
        try:
            os.remove(path)
        except Exception as e:
            raise RuntimeError(f"Failed to delete database at {path}: {e}")

        if os.path.exists(path):
            raise RuntimeError(
                f"Database at {path} still exists after attempted deletion."
            )
    else:
        print(f"No database found at: {path}")


def main(config_path, api_url="http://127.0.0.1:8000"):
    app = create_app(config_path=config_path, api=api_url, populating=True)
    with app.app_context():
        config = database.read_config_ini(path=config_path)
        about = Service.get(api=api_url)
        statements = Statements.get(agency_preferences=config["agencies"], api=api_url)
        indications = Indications.get(agency_preferences=config["agencies"], api=api_url)
        results = Process.statements(records=statements, all_indications=indications)
        count_columns = [
            "documents_count",
            "indications_count",
            "organizations_count",
            "propositions_count",
            "statements_count",
        ]
        for column in count_columns:
            about[column] = results[column]

        session = flask.current_app.config["SESSION_FACTORY"]()
        try:
            SQL.add_about(record=about, session=session)
            session.commit()

            SQL.add_agents(records=results.get("agents"), session=session)

            SQL.add_biomarkers(records=results.get("biomarkers"), session=session)
            session.commit()

            SQL.add_diseases(records=results.get("diseases"), session=session)
            session.commit()

            SQL.add_documents(records=results.get("documents"), session=session)
            session.commit()

            SQL.add_genes(records=results.get("genes"), session=session)
            session.commit()

            SQL.add_indications(records=results.get("indications"), session=session)
            session.commit()

            SQL.add_statements(records=statements, session=session)
            session.commit()

            SQL.add_therapies(records=results.get("therapies"), session=session)
            session.commit()

            SQL.add_therapy_groups(records=results.get("therapy_groups"), session=session)
            session.commit()

            SQL.add_terms(results=results, session=session)
            session.commit()
        except Exception as e:
            session.rollback()
            sys.exit(f"Error occurred while populating database: {e}")
        finally:
            session.close()
        return "Success!"


if __name__ == "__main__":
    arg_parser = argparse.ArgumentParser(
        prog="Populate web browser sqlite cache(s) from moalmanac api",
        description="Using moalmanac API, populate sqlite3 db for each config",
    )
    arg_parser.add_argument(
        "-a",
        "--api",
        choices=[
            "http://localhost:8080",
            "http://127.0.0.1:8000",
            "https://api.moalmanac.org"
        ],
        default="http://127.0.0.1:8000",
        help="URL for the MOAlmanac API: http://localhost:8080 (local), http://127.0.0.1:8000 (VM), or https://api.moalmanac.org (live)",
    )
    arg_parser.add_argument(
        "-d", "--drop-tables", help="Drop tables before populating", action="store_true"
    )
    args = arg_parser.parse_args()

    for config_file in CONFIG_PATHS:
        if args.drop_tables:
            cache_file = database.read_config_ini(path=config_file)["app"]["cache"]
            cache_path = os.path.join("data", cache_file)
            delete_sqlite_db(path=cache_path)
        print(f"Populating database for {config_file}...")
        main(
            config_path=config_file,
            api_url=args.api,
        )
