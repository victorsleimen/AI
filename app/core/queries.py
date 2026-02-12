# Define your SQL queries here
entities_qry = """SELECT row_number() over (ORDER BY c.id) as id,
                         c.id::int4 as customerid,
                         c.customer_name as customername,
                         n.id::int4 as networkid,
                         n.name as networkname,
                         n.type as networktype,
                         s.id::int4 as siteid,
                         s.name as sitename,
                         s.type as sitetype,
                         s.country as sitecountry,
                         s.city as sitecity,
                         s.latitude as sitelatitude,
                         s.longitude as sitelongitude,
                         l.id::int4 as linkid,
                         l.name as linkname,
                         l.type as linktype,
                         d.id::int4 as deviceid,
                         d.api as deviceapi,
                         d.api_id::int4 as deviceapiid,
                         d.source as devicesource,
                         k.id::int4 as kpiid,
                         k.channel_nb::int4 as kpichannelnb,
                         k.category as kpicategory,
                         k.subtype1 as kpisubtype1,
                         k.subtype2 as kpisubtype2,
                         k.subtype3 as kpisubtype3,
                         k.subtype4 as kpisubtype4,
                         k.unit as kpiunit
                    FROM public.kpis k
                         JOIN public.devices d ON k.device_id = d.id
                         JOIN public.device_link dl ON d.id = dl.device_id
                         JOIN public.links l ON dl.link_id = l.id
                         JOIN public.sites s on l.site_id = s.id
                         JOIN public.networks n on l.network_id = n.id
                         JOIN public.customers c on l.customer_id = c.id
                   WHERE c.id = 4  
                     and d.type = 'sensor' 
                     and d.api_connected = 'y'  
                     and upper(n.type) in ('SCPC', 'HDNA')"""

site_grades_qry = """select sg.id,
                            link_id,
                            timestamp,
                            availability,
                            ib_degradation,
                            ob_degradation,
                            ib_instability,
                            ob_instability,
                            up_time,
                            status,
                            performance,
                            congestion,
                            latency,
                            grade
                       from public.site_grades sg
                      where exists (select 1 
                                      from public.links l 
                                     where l.id = sg.link_id 
                                       and l.customer_id = 4)"""
