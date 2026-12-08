$ErrorActionPreference = 'Continue'
Get-CimInstance Win32_OperatingSystem | Select Caption,OSArchitecture,FreePhysicalMemory
Get-CimInstance Win32_Processor | Select Name,NumberOfCores,NumberOfLogicalProcessors
Get-CimInstance Win32_VideoController | Select Name,DriverVersion
Get-Volume | Select DriveLetter,Size,SizeRemaining
foreach ($tool in @('git','python','node','npm','codex')) { Get-Command $tool -ErrorAction SilentlyContinue | Select Name,Source }
