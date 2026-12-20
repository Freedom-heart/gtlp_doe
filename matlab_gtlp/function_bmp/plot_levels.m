function [phi,pitch] = plot_levels(levels,DoeParm,t)
if nargin<3
    figure;
    t = tiledlayout('flow','TileSpacing','compact');
end
[dose2z,dose2phi] = get_phys(DoeParm,DoeParm.disp_upsampling);
z_phys = dose2z(levels);
phi = dose2phi(levels);
pitch = DoeParm.pixelSize/DoeParm.disp_upsampling;
if min(size(levels))==1
    disp_dim = 1;
else
    disp_dim = 2;
end
if disp_dim==1
    ax = nexttile(t);
    period = length(levels)*DoeParm.pixelSize;
    yyaxis(ax,'left')
    plot(ax,linspace(0,period,length(levels)),levels,'o-','linewidth',1.5)
    ylabel(ax,'Lev.')
    yyaxis(ax,'right') 
    plot(ax,linspace(0,period,length(z_phys)),z_phys,'--','linewidth',1.5)
    ylabel(ax,'Dep.')
    grid(ax,'on')
    grid(ax,'minor')
    set(ax, 'linewidth',1.5, 'fontsize', 9);
else
    ax = nexttile(t);
    imagesc(ax,[0,size(levels,2)*DoeParm.pixelSize],[0,size(levels,1)*DoeParm.pixelSize],levels)
    set(ax, 'linewidth',1.5, 'fontsize', 9);
    ylabel(ax,'um'), xlabel(ax,'um')
    title(ax,'Dose')
    ax = nexttile(t);
    imagesc(ax,[0,size(z_phys,2)*pitch],[0,size(z_phys,1)*pitch],z_phys)
    colorbar(ax)
    set(ax, 'linewidth',1.5, 'fontsize', 9);
    ylabel(ax,'um'), xlabel(ax,'um')
    title(ax,'Profile')
end
end