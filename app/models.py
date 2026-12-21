import sqlalchemy
from sqlalchemy.orm import DeclarativeBase


class Base(sqlalchemy.orm.DeclarativeBase):
    pass

class About(Base):
    __tablename__ = "about"

    id = sqlalchemy.Column(sqlalchemy.Integer, primary_key=True)
    last_updated = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    release = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    documents_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=True)
    indications_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=True)
    organizations_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=True)
    propositions_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Agents(Base):
    __tablename__ = "agents"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    description = sqlalchemy.Column(sqlalchemy.String, nullable=True)
    last_updated = sqlalchemy.Column(sqlalchemy.String, nullable=True)
    documents_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    indications_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Biomarkers(Base):
    __tablename__ = "biomarkers"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    type = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    propositions_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Diseases(Base):
    __tablename__ = "diseases"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    solid_tumor = sqlalchemy.Column(sqlalchemy.Boolean, nullable=True)
    propositions_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Documents(Base):
    __tablename__ = "documents"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    name = sqlalchemy.Column(sqlalchemy.String, nullable=True)
    description = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    url = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    agent_id = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    agent_name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    indications_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Genes(Base):
    __tablename__ = "genes"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    biomarkers_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    propositions_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Indications(Base):
    __tablename__ = "indications"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    description = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    document_id = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    document_name = sqlalchemy.Column(sqlalchemy.String, nullable=True)
    agent_id = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    agent_name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    status = sqlalchemy.Column(sqlalchemy.String, nullable=True)
    # False for non-precision indications curated as analogs for reimbursement
    requires_biomarker = sqlalchemy.Column(
        sqlalchemy.Boolean, nullable=False, default=True
    )
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Statements(Base):
    __tablename__ = "statements"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    json_data = sqlalchemy.Column(sqlalchemy.Text, nullable=False)

class Therapies(Base):
    __tablename__ = "therapies"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    name = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    # JSON list of the therapy's strategies (mechanisms of action), sorted
    therapy_strategy = sqlalchemy.Column(sqlalchemy.Text, nullable=False)
    therapy_type = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    propositions_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class TherapyGroups(Base):
    __tablename__ = "therapy_groups"

    id = sqlalchemy.Column(sqlalchemy.String, primary_key=True)
    # JSON list of {"id", "name"} for each member therapy, sorted by name
    therapies = sqlalchemy.Column(sqlalchemy.Text, nullable=False)
    propositions_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)
    statements_count = sqlalchemy.Column(sqlalchemy.Integer, nullable=False)

class Terms(Base):
    __tablename__ = "terms"

    id = sqlalchemy.Column(sqlalchemy.Integer, primary_key=True)
    table = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    record_id = sqlalchemy.Column(sqlalchemy.String, nullable=False)
    record_name = sqlalchemy.Column(sqlalchemy.String, nullable=True)
    record_description = sqlalchemy.Column(sqlalchemy.String, nullable=True)
