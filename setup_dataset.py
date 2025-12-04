"""
Script para preparar la estructura de carpetas del dataset.
Ejecutar una vez antes de usar el flujo de n8n.
"""
import os

# Ruta base del dataset (puedes cambiarla)
DATASET_PATH = "C:/dataset"

def setup_dataset_folder():
    """Crea las carpetas necesarias para el dataset"""
    
    # Crear carpetas
    folders = [
        DATASET_PATH,
        os.path.join(DATASET_PATH, "images"),
        os.path.join(DATASET_PATH, "images", "original"),
        os.path.join(DATASET_PATH, "images", "annotated"),
        os.path.join(DATASET_PATH, "labels"),  # Para formato YOLO
    ]
    
    for folder in folders:
        os.makedirs(folder, exist_ok=True)
        print(f"✅ Carpeta creada: {folder}")
    
    # Crear archivo CSV con encabezados
    csv_path = os.path.join(DATASET_PATH, "detections.csv")
    if not os.path.exists(csv_path):
        header = "timestamp,detection_id,class_en,class_es,confidence,position,distance,bbox_x1,bbox_y1,bbox_x2,bbox_y2,image_width,image_height,image_filename\n"
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write(header)
        print(f"✅ CSV creado: {csv_path}")
    else:
        print(f"ℹ️ CSV ya existe: {csv_path}")
    
    # Crear archivo de clases para YOLO
    classes_path = os.path.join(DATASET_PATH, "classes.txt")
    if not os.path.exists(classes_path):
        classes = [
            "person", "bicycle", "car", "motorcycle", "bus", "truck",
            "traffic light", "bench", "cat", "dog", "backpack", "handbag",
            "suitcase", "bottle", "cup", "chair", "couch", "bed",
            "dining table", "laptop", "mouse", "remote", "keyboard",
            "cell phone", "book", "clock", "scissors"
        ]
        with open(classes_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(classes))
        print(f"✅ Clases creadas: {classes_path}")
    
    print("\n" + "="*50)
    print("📁 Dataset listo para usar con n8n")
    print("="*50)
    print(f"\nRuta: {DATASET_PATH}")
    print("\nEstructura:")
    print("  dataset/")
    print("  ├── detections.csv      # Registro de detecciones")
    print("  ├── classes.txt         # Lista de clases")
    print("  ├── images/")
    print("  │   ├── original/       # Imágenes sin procesar")
    print("  │   └── annotated/      # Imágenes con bboxes")
    print("  └── labels/             # Anotaciones formato YOLO")


def convert_csv_to_yolo():
    """
    Convierte el CSV de detecciones a formato YOLO.
    Ejecutar después de recolectar datos.
    """
    import csv
    
    csv_path = os.path.join(DATASET_PATH, "detections.csv")
    labels_path = os.path.join(DATASET_PATH, "labels")
    classes_path = os.path.join(DATASET_PATH, "classes.txt")
    
    # Cargar clases
    with open(classes_path, 'r') as f:
        classes = [c.strip() for c in f.readlines()]
    
    # Leer CSV
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        # Agrupar por imagen
        images = {}
        for row in reader:
            filename = row['image_filename']
            if filename not in images:
                images[filename] = {
                    'width': int(row['image_width']),
                    'height': int(row['image_height']),
                    'detections': []
                }
            
            if row['class_en'] != 'none':
                images[filename]['detections'].append({
                    'class': row['class_en'],
                    'bbox': [
                        int(row['bbox_x1']),
                        int(row['bbox_y1']),
                        int(row['bbox_x2']),
                        int(row['bbox_y2'])
                    ]
                })
    
    # Crear archivos de anotación YOLO
    for filename, data in images.items():
        label_file = filename.replace('.jpg', '.txt').replace('capture_', '')
        label_path = os.path.join(labels_path, label_file)
        
        with open(label_path, 'w') as f:
            for det in data['detections']:
                try:
                    class_id = classes.index(det['class'])
                except ValueError:
                    continue
                
                # Convertir bbox a formato YOLO (normalizado, centro)
                x1, y1, x2, y2 = det['bbox']
                w, h = data['width'], data['height']
                
                x_center = ((x1 + x2) / 2) / w
                y_center = ((y1 + y2) / 2) / h
                box_width = (x2 - x1) / w
                box_height = (y2 - y1) / h
                
                f.write(f"{class_id} {x_center:.6f} {y_center:.6f} {box_width:.6f} {box_height:.6f}\n")
        
        print(f"✅ {label_file}")
    
    print(f"\n✅ Conversión completada. {len(images)} archivos de anotación creados.")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--convert":
        convert_csv_to_yolo()
    else:
        setup_dataset_folder()
        print("\n💡 Para convertir CSV a YOLO después de recolectar datos:")
        print("   python setup_dataset.py --convert")
