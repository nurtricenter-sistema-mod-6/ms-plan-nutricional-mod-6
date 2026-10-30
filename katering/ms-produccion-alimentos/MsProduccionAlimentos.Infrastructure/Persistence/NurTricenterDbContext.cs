using Microsoft.EntityFrameworkCore;
using MsProduccionAlimentos.Application.Interfaces;
using MsProduccionAlimentos.Application.ReadModels;
using MsProduccionAlimentos.Domain.Aggregates;
using MsProduccionAlimentos.Domain.Enums;
using MsProduccionAlimentos.Domain.ValueObjects;
using MsProduccionAlimentos.Infrastructure.Inbox;
using MsProduccionAlimentos.Infrastructure.Outbox;

namespace MsProduccionAlimentos.Infrastructure.Persistence;

public class NurTricenterDbContext : DbContext, INurTricenterDbContext
{
    public NurTricenterDbContext(DbContextOptions<NurTricenterDbContext> options) : base(options) { }

    public DbSet<OrdenProduccion> OrdenesProd => Set<OrdenProduccion>();
    public DbSet<Paquete> Paquetes => Set<Paquete>();
    public DbSet<OutboxMessage> OutboxMessages => Set<OutboxMessage>();
    public DbSet<EventoProcesado> EventosProcesados => Set<EventoProcesado>();
    public DbSet<PacienteCatering> PacientesCatering => Set<PacienteCatering>();
    public DbSet<DireccionEntregaDia> DireccionesEntregaDia => Set<DireccionEntregaDia>();

    IQueryable<OrdenProduccion> INurTricenterDbContext.OrdenesProd => OrdenesProd;
    IQueryable<Paquete> INurTricenterDbContext.Paquetes => Paquetes;

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        ConfigurarOrdenProduccion(modelBuilder);
        ConfigurarPaquete(modelBuilder);
        ConfigurarOutboxMessage(modelBuilder);
        ConfigurarIntegracion(modelBuilder);
    }

    private static void ConfigurarOrdenProduccion(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<OrdenProduccion>(entity =>
        {
            entity.ToTable("OrdenesProd");

            entity.HasKey(o => o.Id);
            entity.Property(o => o.Id)
                .HasConversion(id => id.Valor, guid => OrdenId.De(guid));

            entity.Property(o => o.EncargadoCocinaId)
                .IsRequired();

            entity.Property(o => o.LoteProduccion)
                .HasMaxLength(100)
                .IsRequired();

            entity.Property(o => o.Estado)
                .HasConversion<string>()
                .HasMaxLength(30)
                .IsRequired();

            entity.Property(o => o.Fecha)
                .IsRequired();

            entity.OwnsMany(o => o.Items, item =>
            {
                item.ToTable("OrdenItems");

                item.HasKey(i => i.Id);
                item.Property(i => i.Id)
                    .HasConversion(id => id.Valor, guid => ItemOrdenId.De(guid));

                item.Property(i => i.RecetaId).IsRequired();
                item.Property(i => i.CantidadRequerida).IsRequired();
                item.Property(i => i.CantidadPreparada).IsRequired();

                item.WithOwner().HasForeignKey("OrdenProduccionId");
            });

            entity.Navigation(o => o.Items)
                .HasField("_items")
                .UsePropertyAccessMode(PropertyAccessMode.Field);
        });
    }

    private static void ConfigurarPaquete(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<Paquete>(entity =>
        {
            entity.ToTable("Paquetes");

            entity.HasKey(p => p.Id);
            entity.Property(p => p.Id)
                .HasConversion(id => id.Valor, guid => PaqueteId.De(guid));

            entity.Property(p => p.PacienteId).IsRequired();

            entity.Property(p => p.OrdenId)
                .HasConversion(id => id.Valor, guid => OrdenId.De(guid))
                .IsRequired();

            entity.Property(p => p.Fecha).IsRequired();

            entity.Property(p => p.Estado)
                .HasConversion<string>()
                .HasMaxLength(30)
                .IsRequired();

            entity.OwnsOne(p => p.Etiqueta, etiqueta =>
            {
                etiqueta.Property(e => e.NombrePaciente)
                    .HasColumnName("Etiqueta_NombrePaciente")
                    .HasMaxLength(200)
                    .IsRequired();
                etiqueta.Property(e => e.DireccionEntrega)
                    .HasColumnName("Etiqueta_DireccionEntrega")
                    .HasMaxLength(300)
                    .IsRequired();
                etiqueta.Property(e => e.NumeroId)
                    .HasColumnName("Etiqueta_NumeroId")
                    .HasMaxLength(50)
                    .IsRequired();
            });

            entity.OwnsMany(p => p.Porciones, porcion =>
            {
                porcion.ToTable("Porciones");

                porcion.HasKey(p => p.Id);
                porcion.Property(p => p.Id)
                    .HasConversion(id => id.Valor, guid => PorcionId.De(guid));

                porcion.Property(p => p.RecetaId).IsRequired();
                porcion.Property(p => p.Cantidad).HasPrecision(10, 2).IsRequired();
                porcion.Property(p => p.EstaEnvasada).IsRequired();

                porcion.WithOwner().HasForeignKey("PaqueteId");
            });

            entity.Navigation(p => p.Porciones)
                .HasField("_porciones")
                .UsePropertyAccessMode(PropertyAccessMode.Field);
        });
    }

    private static void ConfigurarOutboxMessage(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<OutboxMessage>(entity =>
        {
            entity.ToTable("OutboxMessages");

            entity.HasKey(m => m.Id);
            entity.Property(m => m.Tipo).IsRequired().HasMaxLength(200);
            entity.Property(m => m.RoutingKey).IsRequired().HasMaxLength(200);
            entity.Property(m => m.Payload).IsRequired();
            entity.Property(m => m.OcurridoEn).IsRequired();
            entity.HasIndex(m => m.ProcesadoEn);
        });
    }

    // Inbox del consumidor RabbitMQ y réplica local de datos de catering (read model).
    private static void ConfigurarIntegracion(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<EventoProcesado>(entity =>
        {
            entity.ToTable("EventosProcesados");
            entity.HasKey(e => e.MessageId);
            entity.Property(e => e.MessageId).HasMaxLength(100);
            entity.Property(e => e.RoutingKey).IsRequired().HasMaxLength(200);
            entity.Property(e => e.Payload).IsRequired();
            entity.Property(e => e.RecibidoEn).IsRequired();
        });

        modelBuilder.Entity<PacienteCatering>(entity =>
        {
            entity.ToTable("PacientesCatering");
            entity.HasKey(p => p.PacienteId);
            entity.Property(p => p.Nombre).HasMaxLength(200);
            entity.Property(p => p.NroIdentificacion).HasMaxLength(30);
            entity.Property(p => p.Direccion).HasMaxLength(300);
            entity.Property(p => p.Referencia).HasMaxLength(300);
            entity.Property(p => p.Zona).HasMaxLength(100);
            entity.Property(p => p.Latitud).HasPrecision(9, 6);
            entity.Property(p => p.Longitud).HasPrecision(9, 6);
        });

        modelBuilder.Entity<DireccionEntregaDia>(entity =>
        {
            entity.ToTable("DireccionesEntregaDia");
            entity.HasKey(d => new { d.PacienteId, d.Fecha });
            entity.Property(d => d.Direccion).IsRequired().HasMaxLength(300);
            entity.Property(d => d.Referencia).HasMaxLength(300);
            entity.Property(d => d.Zona).HasMaxLength(100);
            entity.Property(d => d.Latitud).HasPrecision(9, 6);
            entity.Property(d => d.Longitud).HasPrecision(9, 6);
        });
    }
}
