// Prusa-Connect-Local-Modul für den Sintratec Kit (Kit Control by Rat3d).
// Das sdk hat noch keine veröffentlichte Version: der Build (GitHub Actions) holt
// prusa3d/prusa-connect nach .core und biegt es mit replace dorthin.
module github.com/martinronz2684/sintratec-kit

go 1.26.11

require github.com/prusa3d/prusa-connect/sdk v0.0.0

replace github.com/prusa3d/prusa-connect/sdk => ./.core/sdk
