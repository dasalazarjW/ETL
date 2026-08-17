SELECT
  FROM_UNIXTIME(starttime, 'yyyy-MM-dd') AS Fecha,
  FROM_UNIXTIME(starttime, 'HH:mm') AS Hora,
  CASE
    WHEN a.mnc IN ('02') THEN 'Movistar'
    WHEN a.mnc IN ('03') THEN 'Claro'
    WHEN a.mnc IN ('01') THEN 'Entel'
  END AS operator,
  b.layer2name,
  b.layer4name,
  b.site_name,
  (SUM(l4_ul_throughput) + SUM(l4_dw_throughput))/(1024*1024*1024) AS TRAFICO_TOTAL_B
FROM {{SOURCE_TABLE}} a, nethouse.dim_loc_cgisai b
WHERE a.mcc = 730 AND a.cgisai = b.cgisai
GROUP BY
  FROM_UNIXTIME(starttime, 'yyyy-MM-dd'),
  FROM_UNIXTIME(starttime, 'HH:mm'),
  CASE
    WHEN a.mnc IN ('02') THEN 'Movistar'
    WHEN a.mnc IN ('03') THEN 'Claro'
    WHEN a.mnc IN ('01') THEN 'Entel'
  END,
  b.layer2name,
  b.layer4name,
  b.site_name
ORDER BY Hora ASC
