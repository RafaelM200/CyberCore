# CyberCore

![CyberCore](captura.png)

Aplicação gráfica de monitorização e controlo do sistema para **Arch Linux**, escrita em Python com PySide6. Tem um tema cyberpunk (cyan e rosa sobre fundo escuro) e foi pensada para funcionar bem com o Hyprland.

## Funcionalidades

A interface tem um separador por área:

| Separador | O que faz |
| --- | --- |
| **OVERVIEW** | CPU, RAM e armazenamento em tempo real |
| **HISTORY** | Gráficos do histórico recente de CPU e RAM |
| **HARDWARE** | Nome da máquina, sistema, kernel, arquitetura, versão do Python e frequência do CPU |
| **NETWORK** | Velocidade de receção e envio |
| **PROCESSES** | Lista de processos e botão para terminar o processo selecionado, com confirmação |
| **UPDATES** | Verifica atualizações disponíveis com `pacman -Qu` (não instala nada) |
| **SERVICES** | Lista serviços `systemd` e permite iniciar ou parar o selecionado, com confirmação |
| **THERMALS** | Temperaturas e ventoinha, com alertas e histórico guardado em CSV |
| **POWER** | Desligar, reiniciar e suspender, com confirmação (também disponível no botão ⏻ do cabeçalho) |

## Requisitos

- Arch Linux (ou outra distribuição com `systemd`; o separador UPDATES só funciona com `pacman`)
- Python 3.10 ou superior
- [PySide6](https://pypi.org/project/PySide6/) e [psutil](https://pypi.org/project/psutil/)
- `lm_sensors` (opcional, para as leituras de temperatura e ventoinha)

## Instalação

### Opção 1: pacotes do Arch (recomendado)

```bash
sudo pacman -S python-psutil pyside6 lm_sensors
git clone https://github.com/RafaelM200/cybercore.git
cd cybercore
python cybercore.py
```

### Opção 2: ambiente virtual

O Arch não permite `pip install` fora de um ambiente virtual.

```bash
git clone https://github.com/RafaelM200/cybercore.git
cd cybercore
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python cybercore.py
```

Para as temperaturas, instala também o `lm_sensors` (`sudo pacman -S lm_sensors`) e corre `sudo sensors-detect` uma vez.

## Notas de utilização

- **Permissões:** a aplicação **nunca pede acesso de root**. Iniciar ou parar serviços do sistema pode falhar por falta de permissões, e a aplicação mostra o erro. Desligar, reiniciar e suspender dependem da política do teu sistema (`polkit`).
- **Histórico de temperaturas:** as leituras são guardadas em `~/CyberCore/thermal_history.csv` (a pasta é criada automaticamente). O ficheiro cresce com o tempo e pode ser apagado quando quiseres.
- **Confirmações:** terminar processos, parar serviços e as ações de energia pedem sempre confirmação.

## Licença

[MIT](LICENSE)
