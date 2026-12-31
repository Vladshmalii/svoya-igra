import os
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

def parse_siq_file(siq_path: Path, extract_media_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Parse a .siq file (which is a ZIP archive with content.xml and media)."""
    if not zipfile.is_zipfile(siq_path):
        raise ValueError(f"File {siq_path} is not a valid zip/siq archive")

    with zipfile.ZipFile(siq_path, "r") as z:
        if "content.xml" not in z.namelist():
            raise ValueError("content.xml not found inside .siq")

        xml_data = z.read("content.xml")
        root = ET.fromstring(xml_data)

        # XML namespace handling
        ns = ""
        if root.tag.startswith("{"):
            ns = root.tag.split("}")[0] + "}"

        package_name = root.attrib.get("name", siq_path.stem)
        rounds_data = []

        # If extract_media_dir is given, extract Images and Audio
        if extract_media_dir:
            extract_media_dir.mkdir(parents=True, exist_ok=True)
            for file_name in z.namelist():
                if file_name.startswith("Images/") or file_name.startswith("Audio/"):
                    z.extract(file_name, extract_media_dir)

        for r_idx, r_elem in enumerate(root.findall(f".//{ns}round")):
            round_name = r_elem.attrib.get("name", f"Раунд {r_idx + 1}")
            themes_data = []

            for t_elem in r_elem.findall(f".//{ns}theme"):
                theme_name = t_elem.attrib.get("name", "Тема")
                questions_data = []

                for q_elem in t_elem.findall(f".//{ns}question"):
                    price = int(q_elem.attrib.get("price", "100"))

                    # Scenario text and media
                    question_text = ""
                    image_file = None
                    audio_file = None

                    for atom in q_elem.findall(f".//{ns}atom"):
                        atom_type = atom.attrib.get("type", "")
                        atom_text = (atom.text or "").strip()

                        if atom_type == "image":
                            image_file = atom_text.lstrip("@")
                        elif atom_type == "voice" or atom_type == "audio":
                            audio_file = atom_text.lstrip("@")
                        elif not atom_type:
                            if atom_text:
                                question_text += atom_text + " "

                    # Answers
                    answers = []
                    for ans_elem in q_elem.findall(f".//{ns}right/{ns}answer"):
                        if ans_elem.text:
                            answers.append(ans_elem.text.strip())

                    answer_text = answers[0] if answers else "Ответ не указан"

                    questions_data.append({
                        "price": price,
                        "question": question_text.strip() or f"Вопрос за {price}",
                        "answer": answer_text,
                        "image": f"/media/Images/{image_file}" if image_file else None,
                        "audio": f"/media/Audio/{audio_file}" if audio_file else None,
                    })

                if questions_data:
                    themes_data.append({
                        "name": theme_name,
                        "questions": questions_data,
                    })

            if themes_data:
                rounds_data.append({
                    "name": round_name,
                    "themes": themes_data,
                })

        return {
            "name": package_name,
            "rounds": rounds_data,
        }
