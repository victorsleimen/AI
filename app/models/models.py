from sqlalchemy import Column, Integer, String, Float, DateTime, UniqueConstraint
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class Entities(Base):
    __tablename__ = 'entities'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    customerId = Column(Integer)
    customerName = Column(String)
    networkId = Column(Integer)
    networkName = Column(String)
    networkType = Column(String)
    siteId = Column(Integer)
    siteName = Column(String)
    siteType = Column(String)
    siteCountry = Column(String)
    siteCity = Column(String)
    siteLatitude = Column(Float)
    siteLongitude = Column(Float)
    linkId = Column(Integer)
    linkName = Column(String)
    linkType = Column(String)
    deviceId = Column(Integer)
    deviceApi = Column(String)
    deviceApiId = Column(Integer)
    deviceSource = Column(String)
    kpiId = Column(Integer)
    kpiChannelNb = Column(Integer) 
    kpiCategory = Column(String)
    kpiSubtype1 = Column(String)
    kpiSubtype2 = Column(String)
    kpiSubtype3 = Column(String)
    kpiSubtype4 = Column(String)
    kpiUnit = Column(String)

class KPIs(Base):
    __tablename__ = 'kpis'
    __table_args__ = (
        UniqueConstraint('kpiId', 'timestamp', 'deviceId', name='kpis_unique_idx'),
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)  # serial
    kpiId = Column(Integer)  # integer
    timestamp = Column(DateTime)  # timestamp
    max = Column(Float)  # double precision
    min = Column(Float)  # double precision
    avg = Column(Float)  # double precision
    StandardDeviation = Column(Float)  # double precision
    totalRawEntries = Column(Integer)  # integer
    linkId = Column(Integer)  # integer
    deviceId = Column(Integer)  # integer


class SiteGrades(Base):
    __tablename__ = 'site_grades'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    linkId = Column(Integer)
    timestamp = Column(DateTime)
    availability = Column(Float)
    ibDegradation = Column(Float)
    obDegradation = Column(Float)
    ibInstability = Column(Float)
    obInstability = Column(Float)
    upTime = Column(Float)
    status = Column(String)
    performance = Column(Float)
    congestion = Column(Float)
    latency = Column(Float)
    grade = Column(String)
