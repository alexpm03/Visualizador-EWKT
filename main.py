import sys
from PySide6.QtWidgets import QApplication

from ui_main import MainWindow


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()


""" 
SELECT ST_AsEWKT(geom) FROM facets; 
SELECT ST_AsEWKT(geom) FROM facets WHERE figid = 1; 
SELECT ST_AsEWKT(geom) FROM facets WHERE figid IN (1,2,3); 
SELECT ST_AsEWKT(ray) FROM rayos WHERE ray IS NOT NULL; 
SELECT ST_AsEWKT(st_makeline) FROM final_rayos WHERE pointid BETWEEN 1 AND 400; 
SELECT ST_AsEWKT(st_makeline) FROM final_rayos WHERE pointid = 20 LIMIT 5; 
SELECT ST_AsEWKT(ST_Union(geom)) FROM facets; 
SELECT ST_AsEWKT( ST_Buffer( ST_SetSRID(ST_MakePoint(x, y, 0), 0), 0.05 ) ) FROM generate_series(0,50) AS x, generate_series(0,50) AS y; 
SELECT ventana_text FROM ventanas_reflexion_raw LIMIT 1200;
SELECT keller FROM conos_keller LIMIT 5;
SELECT ST_AsEWKT(edge1) AS geom FROM conos_keller WHERE edge1 IS NOT NULL;
"""    