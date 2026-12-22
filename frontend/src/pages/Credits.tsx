const C = "https://commons.wikimedia.org/wiki/File:";
const BY3 = "https://creativecommons.org/licenses/by/3.0/";
// what, title, file page, author, licence, licence link
const CREDITS: [string, string, string, string, string, string?][] = [
  ["Harvest video on the first page", "Pryor Farms 2017 Corn Harvest, Woodbine, Iowa. Cut shorter, made smaller, colours made stronger, sound removed.", "Pryor_Farms_2017_Corn_Harvest_Woodbine_Iowa.webm", "Midwest Sky Productions", "CC BY 3.0", BY3],
  ["Planter photo", "Iowa farmer planting soybeans with a no-till planter", "Soil_Health_(20220420-NRCS-UNK-063).jpg", "USDA", "Public domain"],
  ["Soil photo", "Healthy soil with an earthworm, 2014", "20140918-NRCS-LSC-0478_(15269454016).jpg", "Lance Cheung, USDA", "Public domain"],
  ["Grain elevator photo", "Conquest, Saskatchewan. Cropped.", "Conquest,_Saskatchewan_2016.jpg", "Canadaadanac", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"],
  ["Home page photo", "Winter wheat harvest near Beach, North Dakota", "Harvest_NR_04_(38143676574).jpg", "USDA NRCS Montana", "Public domain"],
  ["Birdsong", "American robin, Yellowstone. Made louder.", "Yellowstone_sound_library_-_American_Robin_-_001.mp3", "NPS and MSU Acoustic Atlas, Jennifer Jerrett", "Public domain"],
];

export default function Credits() {
  return (
    <>
      <h1>Photo, video and sound credits</h1>
      <p className="lead">These are real farms and real recordings, shared freely through Wikimedia Commons. The people who made them do not endorse this site.</p>
      <div className="card scroll"><table><thead><tr><th>Where</th><th>What</th><th>By</th><th>Licence</th></tr></thead>
        <tbody>{CREDITS.map(([where, what, file, by, licence, url]) => <tr key={file}><td>{where}</td><td><a href={C + file} target="_blank" rel="noreferrer">{what}</a></td><td>{by}</td><td>{url ? <a href={url} target="_blank" rel="noreferrer">{licence}</a> : licence}</td></tr>)}</tbody></table></div>
      <p className="note">The 3D farm is drawn by this site. Crop colours, dates and prices never come from these pictures.</p>
    </>
  );
}
